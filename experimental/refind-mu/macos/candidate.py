#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Assemble a private unlocked-device candidate; never runs a device command."""
import argparse
import gzip
import io
import json
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import tarfile
import tempfile
import tomllib
from uuid import UUID
from zipfile import ZipFile, BadZipFile
import zlib

import preflight as p

a = p.a
HERE = p.HERE
ARTIFACT = "d77eea30b4ce4af2795e7b6fba975c5ae70d124025b963dee95e427f5befed6d"
SERIES = {"linux-erhai", "linux-erhai-testing"}


def hex_array(data):
    return "{" + ",".join(hex(x) for x in data) + "}"


def guid_initializer(s):
    obj = UUID(s)
    return "{%#x,%#x,%#x,%s}" % (*obj.fields[:3], hex_array(obj.bytes[8:]))


def readback_id(gpts):
    found = []
    for path in gpts:
        if not path:
            continue
        tab = p.record(path)["partitiontable"]
        for pp in tab["partitions"]:
            if pp["name"] == "boot_a":
                a.need(pp["size"] * tab["sectorsize"] == p.LIMIT, "whole boot_a capacity does not match OPD2413")
                found.append(p.guid(pp["uuid"]))
    a.need(len(found) == 1, "require exactly one boot_a from saved UFS GPTs")
    return found[0]


def abi_evidence(fdt, b):
    names = a.read("fdtget", "-l", fdt, "/reserved-memory").decode().split()
    cvp = [s for s in names if s.startswith("cvp") and "@" in s]
    a.need(len(cvp) == 1, "saved FDT has no unambiguous CVP reservation")
    values = [int(x,16) for x in a.read("fdtget","-t","x",fdt,"/reserved-memory/"+cvp[0],"reg").decode().split()]
    a.need(len(values) == 4, "expected 64-bit CVP base/size in ABL FDT")
    base,n=(values[0]<<32)|values[1],(values[2]<<32)|values[3]
    want=b["boot"]["stage0"]["mailbox_base"]
    a.need(base==want and n>=4096, "CVP witness page not within pinned reservation")
    bootargs=a.read("fdtget","-t","s",fdt,"/chosen","bootargs").decode().split()
    slot=[v for v in bootargs if v.startswith("androidboot.slot_suffix=")]
    a.need(slot==["androidboot.slot_suffix=_a"], "captured ABL bootargs do not prove exactly slot A")
    a.need(not set(b["boot"]["stage0"]["charger_bootargs"]+b["boot"]["stage0"]["recovery_bootargs"]) & set(bootargs),
           "refusing captured off-mode charger or recovery FDT")
    a.need(re.fullmatch(r"cvp[A-Za-z0-9_@.-]+",cvp[0]),"unexpected CVP name in target FDT")
    return cvp[0]


def exact_route(x, rows):
    route=p.record(x.route_manifest)
    p.route_inventory(route,rows)
    a.match("exact Route A FAT image",a.digest(x.route_image),route["image_sha256"])
    a.fat_geometry(x.route_image)
    a.match("multi-kernel archive",a.digest(x.arch_artifact),ARTIFACT)
    source_pin=json.loads((a.REPO/"sources.lock").read_text())["perpetua_kernel"]["commit"]
    expected={"linux-erhai": ("kernel-packages/linux-erhai-1_epoch_7.3.7-4-aarch64.pkg.tar.xz",
                              "7.3.7-perpetua-erhai-4"),
              "linux-erhai-testing": ("testing-packages/linux-erhai-testing-1_epoch_7.3.7-1-aarch64.pkg.tar.xz",
                                      "7.3.7-perpetua-erhai-testing-1")}
    info=route["inputs"]
    a.need("linux-erhai" in info and set(info).issubset(SERIES),"unexpected Arch package roles")
    plan=runpy.run_path(str(HERE.parent/"route-a.py"))
    names={series:plan["uki_path"](series,item) for series,item in info.items()}
    required=set(a.FILE_HASHES)|{a.CONFIG_PATH,*names.values()}
    a.need(route["files"].keys()==required,"incomplete or unexpected Route A inventory")
    options=plan["command_line"](route["layout"])
    with ZipFile(x.arch_artifact) as z, tempfile.TemporaryDirectory(prefix="route-a-input-") as tmp:
        table=Path(tmp)
        for i,(name,want) in enumerate(route["files"].items()):
            readback=table/f"file-{i}"
            a.run("mcopy","-i",x.route_image,"::/"+name,readback)
            a.match(name,a.digest(readback),want)
            if name in a.FILE_HASHES:
                a.match(name,want,a.FILE_HASHES[name])
            elif name==a.CONFIG_PATH:
                a.need(readback.read_text()==plan["menu"](info),"unreviewed Route A menu")
            else:
                series=next(key for key,val in names.items() if val==name)
                item=info[series]
                package,release=expected[series]
                a.need(item["release"]==release,"unreviewed kernel release")
                with tarfile.open(fileobj=io.BytesIO(a.zip_member(z,package,128<<20)),mode="r:xz") as pkg:
                    members={k:[m for m in pkg.getmembers() if m.name.removeprefix("./")==
                                f"usr/lib/erhai/kernels/{release}/{filename}"]
                             for k,filename in ((".linux","Image"),(".dtb","sm8750-erhai.dtb"),
                                                ("modules","modules.sha256"))}
                    for key, hits in members.items():
                        a.need(len(hits)==1 and hits[0].isfile(),"missing or ambiguous archive payload")
                        with pkg.extractfile(hits[0]) as f:
                            a.match(key,a.sha(f.read()),item[key])
                a.app(readback)
                sections=json.loads(a.read("ukify","inspect",readback,"--json=short"))
                a.need(not ({".dtbauto",".profile"} & sections.keys()),"unreviewed UKI DTB override or profile")
                for key in (".linux",".dtb",".initrd"):
                    a.match(key,sections[key]["sha256"],item[key])
                for key,value in ((".uname",release),(".cmdline",options)):
                    a.need(sections[key]["text"].rstrip(chr(0)+"\n")==value,f"{key} differs from Route A")
    return {"source":source_pin,"archive":ARTIFACT,"inputs":info,
            "uki":{k:v for k,v in route["files"].items() if k.startswith("EFI/ArchErhai/")}}


def auth_inputs(x, rows):
    req=("receipt","receipt_sig","trusted_public_key","sign_key","observation","fdt","stock_backup",
         "route_manifest","route_image","arch_artifact")
    a.need(all(getattr(x,key) for key in req), "need signed saved evidence, matching Route A artifacts and a local signing key")
    a.run("openssl","dgst","-sha256","-verify",a.regular(x.trusted_public_key),
          "-signature",a.regular(x.receipt_sig),a.regular(x.receipt))
    receipt=p.record(x.receipt)
    a.need(receipt["purpose"]=="OPD2413-ROUTE-A-LOCAL-CANDIDATE" and receipt["active_slot"]=="a",
           "incompatible input receipt purpose/slot")
    paths={"mu_boot":x.mu_boot,"observation":x.observation,"fdt":x.fdt,"stock_backup":x.stock_backup,
           "bundle_manifest":x.bundle/"install.json","memory":x.memory_map,
           "route_manifest":x.route_manifest,"route_image":x.route_image}
    a.need(receipt["sha256"] == {k:a.digest(v) for k,v in paths.items()} and
           receipt["gpt_sha256"] == [a.digest(v) for v in x.layout], "signed receipt differs from local inputs")
    obs=p.record(x.observation)
    plan=runpy.run_path(str(a.REPO/"installer/erhai-plan"))
    plan["doctor"](obs)
    stock=plan["verify_backup"](a.regular(x.stock_backup))
    a.need(obs["active_slot"]=="a" and stock["slot"]=="a" and
           stock["device"]["android_build"]==obs["android_build"], "backup and active ColorOS slot/build mismatch")
    return readback_id(x.layout),exact_route(x, rows)


def source_kernel(raw, info):
    body=raw[:info["original_size"]] if info else raw
    nk,nr=p.word(body,8),p.word(body,12)
    image=body[p.PAGE:p.PAGE+nk]
    kernel,suffix=p.maybe_gzip(image)
    wrapped=kernel.startswith(b"UNCOMPRESSED_IMG")
    return (body[:p.PAGE],kernel[20:] if wrapped else kernel,
            body[p.PAGE+p.aligned(nk):p.PAGE+p.aligned(nk)+nr],suffix,wrapped,image.startswith(b"\x1f\x8b"))


def assemble(parts, cold, shim, place):
    head,k,ram,suffix,qcom,zipped=parts
    start,shim_at,end=place["original_limit"],place["shim_offset"],place["end"]
    a.need(0<len(cold)<=65536 and start>=len(k) and start+len(cold)<=shim_at and shim_at+len(shim)<=end,
           "cannot compose non-overlapping cold router")
    b=bytearray(shim_at+len(shim))
    b[:len(k)]=k
    b[start:start+len(cold)]=cold
    b[shim_at:]=shim
    struct.pack_into("<I",b,0,0x14000000|(start>>2))
    struct.pack_into("<Q",b,16,end)
    raw=(b"UNCOMPRESSED_IMG"+struct.pack("<I",len(b))+b) if qcom else bytes(b)
    field=(gzip.compress(raw,mtime=0)+suffix) if zipped else raw
    a.need(zipped or not suffix,"unexpected raw appended FDT boundary")
    h=bytearray(head)
    struct.pack_into("<I",h,8,len(field))
    struct.pack_into("<I",h,1580,0)
    payload=h+field+bytes(-len(field)%p.PAGE)+ram+bytes(-len(ram)%p.PAGE)
    a.need(len(payload)<p.LIMIT-65536,"sealed candidate exceeds boot_a capacity")
    return payload


def verified_candidate(raw, hook, expected, facts, original):
    meta=hook["parse_avb_footer"](raw)
    a.need(meta and meta["original_size"]==len(expected) and meta["partition_size"]==p.LIMIT and
           raw[:len(expected)]==expected and meta["algorithm"]==0, "private candidate AVB byte readback differs")
    keys=("props","rollback_index","rollback_index_location","flags")
    a.need(not original or all(meta[k]==original[k] for k in keys),"boot version/AVB policy fields changed")
    a.need(facts["shim_offset"]>=facts["original_limit"]+65536,"bad readback section ordering")


def definitions(path, x, board, parts, layout, boot_uuid, out, candidate_hash, ticket):
    b=board["boot"]["stage0"]
    spmi=board["adt"]["chosen"]["erhai-torch"]["u64"]
    legacy=p.LEGACY
    env=dict(RA_SPMI_CORE=spmi["spmi-core"],RA_SPMI_CONFIG=spmi["spmi-config"],
             RA_SPMI_OBSERVER=spmi["spmi-observer"],RA_SPMI_CHANNELS=spmi["spmi-channels"],
             RA_MAILBOX=b["mailbox_base"],RA_SDAM_OFFSET=b["sdam_offset"],RA_SDAM_PPID=b["sdam_ppid"],
             RA_SDAM_HEADER=b["sdam_header_offset"],RA_SDAM_ID=b["sdam_header_value"],
             RA_KERNEL_LOAD=b["kernel_load"],RA_DTB_WINDOW=b["dtb_window"],RA_INITRD_TOP=b["initrd_top"],
             RA_LEGACY_BASE=legacy["request_base"],RA_LEGACY_STRIDE=legacy["request_stride"],
             RA_LEGACY_SLOTS=legacy["request_slots"],RA_ANDROID_WORD=legacy["android_value"],
             RA_KEY0=int.from_bytes(ticket[:8],"little"),RA_KEY1=int.from_bytes(ticket[8:16],"little"),
             RA_COLD_OFFSET=parts["original_limit"],RA_SHIM_OFFSET=parts["shim_offset"],RA_IMAGE_END=parts["end"],
             RA_BOOT_BYTES=p.LIMIT,RA_REAL_INPUTS=int(not x.fixture))
    data="".join(f"#define {k} {v:#x}ULL\n" for k,v in env.items())
    for role, name in (("CHARGER","charger_bootargs"),("RECOVERY","recovery_bootargs")):
        data+=f"#define RA_{role}_TOKENS {json.dumps(' '.join(b[name]))}\n"
    data+=f"#define RA_CVP_NAME {json.dumps(x.cvp_name)}\n"
    data+=f"#define RA_BOOT_GUID {guid_initializer(boot_uuid)}\n"
    data+=f"#define RA_MAC_ESP_GUID {guid_initializer(layout['macos_esp']['guid'])}\n"
    for name,key in (("BIN","BOOT.BIN"),("APP","UniXNU.efi"),("CFG","unixnu.toml")):
        data+=f"#define RA_MAC_{name}_HASH {hex_array(bytes.fromhex(a.digest(x.bundle/key)))}\n"
        data+=f"#define RA_MAC_{name}_BYTES {(x.bundle/key).stat().st_size}ULL\n"
    data+=f"#define RA_BOOT_HASH {hex_array(candidate_hash)}\n"
    (path/"BoardBuild.h").write_text(data)
    (path/"ColdLayout.h").write_text(f"#define RA_COLD_OFFSET {parts['original_limit']:#x}\n")


def build(x):
    u=x.upstream.resolve()
    mu=x.mu_headers.resolve()
    a.need(a.read("git","-C",mu,"rev-parse","HEAD").decode().strip()==p.PINS["mu_headers"] and
           not a.read("git","-C",mu,"status","--porcelain","--","MdePkg/Include").strip(),"Mu headers differ from lock")
    b=p.source(u)
    hook=runpy.run_path(str(u/"tools/boot-hook.py"))
    x.bundle=x.bundle.resolve()
    rows=p.geometry(x.layout,b)
    if x.fixture:
        a.need(not any((x.sign_key,x.receipt,x.receipt_sig,x.trusted_public_key)),
               "fixture mode cannot be combined with owner authorization or signing")
        boot_uuid="920fd905-ab4c-484f-88be-ce7e2e17c3ba"
        provenance={"status":"fixture; no hardware functionality"}
        x.cvp_name="cvp_region@9cb00000"
    else:
        boot_uuid,provenance=auth_inputs(x,rows)
        x.cvp_name=abi_evidence(x.fdt,b)
        mem=runpy.run_path(str(u/"tools/erhai-memory.py"))
        actual=mem["extract"](x.fdt)
        a.need(all(actual[k]==p.record(x.memory_map)[k] for k in ("banks","granted","reserved")),
               "saved ABL FDT and private memory map differ")
    a.need(not x.out.exists() and not x.out.is_symlink() and not x.out.resolve().is_relative_to(a.REPO),
           "use a fresh private output directory outside the repository")
    p.store_bundle(x.bundle,x.memory_map,u,rows)
    raw=p.limit_read(x.mu_boot,p.LIMIT)
    old=hook["parse_avb_footer"](raw)
    a.need(x.fixture or (len(raw)==p.LIMIT and old and set(hook["BOOT_VERSION_PROPS"]).issubset(old["props"])),
           "whole saved Mu boot_a with both original Android AVB version properties required")
    original=p.mu_inventory(raw,hook["parse_avb_footer"])
    shim=hook["read_uefi_input"]((x.bundle/"uefi-esp.img").read_bytes())["shim"]
    placement=p.placements(original,len(shim),b)
    ticket=bytes.fromhex(a.sha((a.digest(x.mu_boot)+a.digest(x.bundle/"uefi-esp.img")+boot_uuid).encode()))
    with tempfile.TemporaryDirectory(prefix=".ra-board-",dir=x.out.parent) as tmp:
        w=Path(tmp)
        rich=w/"result"; rich.mkdir(mode=0o700)
        definitions(w,x,b,placement,rows,boot_uuid,rich,bytes(32),ticket)
        s=(u/"boot/stage0/stage0.c").read_text()
        hw=s[s.index("/* ---- MMIO"):s.index("static __attribute__((used, noinline)) int stage0_main")]
        (w/"Stage0Hw.inc").write_text(hw)
        script=HERE/"board/compile.sh"
        a.run("bash",script,u,mu,w,"cold",HERE)
        binary=(w/"cold.bin").read_bytes()
        payload=assemble(source_kernel(raw,old),binary,shim,placement)
        candidate=rich/"boot-a-NOT-FOR-DEVICE.img"
        hook["seal_boot_image"](payload,p.LIMIT,old,u/"tools/build-support/avbtool.py",candidate)
        verified_candidate(candidate.read_bytes(),hook,payload,placement,old)
        definitions(w,x,b,placement,rows,boot_uuid,rich,bytes.fromhex(a.digest(candidate)),ticket)
        a.run("bash",script,u,mu,w,"request",HERE)
        request=rich/"RequestMac.NOT-FOR-DEVICE.efi"
        shutil.copyfile(w/"request.efi",request)
        a.app(request)
        tree={"status":"EXPERIMENTAL-NOT-DEVICE-VERIFIED","hardware_gate":not x.fixture,"active_slot":"a",
              "layout":dict(placement,status="bounded composition; not board-qualified"),"unixnu":p.PIN["commit"],"route_a":provenance,"boot_before":a.digest(x.mu_boot),
              "files":{k.name:a.digest(k) for k in (candidate,request)}}
        report=rich/"candidate.json"; report.write_text(json.dumps(tree,indent=2)+"\n")
        if not x.fixture:
            sig=rich/"candidate.sig"
            a.run("openssl","dgst","-sha256","-sign",a.regular(x.sign_key),"-out",sig,report)
            a.run("openssl","dgst","-sha256","-verify",a.regular(x.trusted_public_key),"-signature",sig,report)
        a.publish_new(rich,x.out)
    print("Local candidate only. No connected device, menu staging, partition write or deployment.")


def main():
    q=argparse.ArgumentParser(description=__doc__)
    q.add_argument("--fixture",action="store_true",help="non-deployable test build; hardware request disabled")
    for f in ("upstream","mu-headers","mu-boot","bundle","memory-map","out"):
        q.add_argument("--"+f,type=Path,required=True)
    q.add_argument("--layout",type=Path,action="append",required=True)
    for f in ("receipt","receipt-sig","trusted-public-key","sign-key","observation","fdt","stock-backup",
              "route-manifest","route-image","arch-artifact"):
        q.add_argument("--"+f,type=Path)
    x=q.parse_args()
    try:
        build(x)
    except (ValueError,TypeError,KeyError,OSError,struct.error,zlib.error,subprocess.CalledProcessError,
            BadZipFile,tarfile.TarError) as e:
        q.exit(1,f"candidate rejected: {e}\n")


if __name__ == "__main__":
    main()
