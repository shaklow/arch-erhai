#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only compatibility audit. A pass never authorizes a device or menu."""
import argparse
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tomllib
import uuid
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import assets as a

PINS = json.loads((HERE / "pins.json").read_text())
PIN = PINS["unixnu"]
LEGACY = PINS["legacy"]
PAGE = 4096
MIB = 1024**2
GIB = 1024**3
LIMIT = 96 * MIB
HASH = re.compile("[0-9a-f]{64}")
CAPABILITY = "NO_REVIEWED_CURRENT_MU_PROVIDER_OR_COLD_ROUTER"
GAL = "macOS lane remains disabled; no deployable EFI menu or boot image is produced"
MAC_ROLES = {
    "macos_esp": ("c12a7328-f81f-11d2-ba4b-00a0c93ec93b", GIB),
    "macos_nvram": ("7e0056a9-c6bc-4a77-bdba-d5535f1c827b", 8 * MIB),
    "macos": ("7c3457ef-0000-11aa-aa11-00306543ecac", None),
}
A_ROLES = {
    "esp": ({MAC_ROLES["macos_esp"][0]}, a.IMAGE_BYTES),
    "linux": ({"0fc63daf-8483-4772-8e79-3d69d8477de4", "b921b045-1df0-41c3-af44-4c6f280d3fae"}, None),
}

# This is deliberately not a user-supplied list of trusted hashes. No known
# provider runs in locked Omarchy Mu and proves the same next cold boot.
HARDWARE_BINDINGS = ()


def record(path, maxbytes=4 * MIB):
    a.need(a.regular(path).stat().st_size <= maxbytes, f"metadata too large: {path.name}")
    return json.loads(path.read_bytes())


def source(root):
    a.need(a.read("git", "-C", root, "rev-parse", "HEAD").decode().strip() == PIN["commit"],
           "need exact v0.12.2 preview commit")
    for name, digest in PIN["files"].items():
        p = root / name
        a.need(p.resolve().is_relative_to(root) and p == p.resolve(), "linked pinned source")
        a.match(name, a.digest(p), digest)
    return tomllib.loads((root / "boards/erhai/board.toml").read_text())


def aligned(x, alignment=PAGE):
    return (x + alignment - 1) // alignment * alignment


def guid(string):
    g = uuid.UUID(string)
    a.need(g.int and str(g) == string.lower(), "need canonical nonzero GPT GUID")
    return str(g)


def geometry(gpts, board):
    all_guids, rows, known = set(), {}, {}
    for idx, file in enumerate(gpts):
        tab = record(file)["partitiontable"]
        a.need(tab["label"] == "gpt" and tab["unit"] == "sectors", "need saved GPT, not partition edits")
        sector = tab["sectorsize"]
        a.need(type(sector) is int and sector in (512, PAGE), "unsupported block size")
        ranges = []
        for row in tab["partitions"]:
            n, unique, kind = row["name"], guid(row["uuid"]), guid(row["type"])
            start, span = row["start"], row["size"]
            a.need(unique not in all_guids, "duplicate GPT PARTUUID")
            all_guids.add(unique)
            a.need(type(start) is int and type(span) is int and start > 0 and span > 0 and
                   start >= tab.get("firstlba", 1) and start + span - 1 <= tab.get("lastlba", 2**63-1),
                   "GPT extents outside usable LBA")
            ranges.append((start, start + span))
            a.need(n not in ("macos_root", "macos_data"), "legacy macOS split layout is not compatible")
            if n in MAC_ROLES or n in A_ROLES or n == "userdata":
                a.need(n not in rows, f"ambiguous GPT label {n}")
                rows[n] = dict(lun=idx, guid=unique, kind=kind, size=span * sector, sector=sector,
                               start=start)
            if n in {p["name"] for p in board["installer"]["protected"]}:
                a.need(n not in known, "ambiguous protected GPT label")
                known[n] = (idx, start, start + span - 1, kind)
        ranges.sort()
        a.need(not any(x[1] > y[0] for x, y in zip(ranges, ranges[1:])), "GPT partitions overlap")
    a.need(set(rows) == {*MAC_ROLES, *A_ROLES, "userdata"},
           "existing ESP/Linux/userdata and all three dedicated macOS partitions required")
    lun = rows["macos"]["lun"]
    a.need(rows["userdata"]["lun"] == lun and rows["userdata"]["start"] == board["installer"]["userdata_first_lba"]
           and rows["userdata"]["kind"] == "1b81e7e6-f50d-419b-a739-2aeef8da3335", "unexpected userdata")
    for p in board["installer"]["protected"]:
        a.need(known.get(p["name"]) == (lun, p["first"], p["last"], p["type"].lower()),
               f"protected GPT entry differs: {p['name']}")
    for n, (kind, size) in MAC_ROLES.items():
        row = rows[n]
        a.need(row["lun"] == lun and row["start"] > rows["userdata"]["start"] and
               row["sector"] == PAGE and row["kind"] == kind and (size is None or row["size"] == size),
               f"macOS GPT identity/size mismatch: {n}")
    a.need(rows["macos"]["size"] >= board["installer"]["macos_gib"] * GIB, "macOS volume too small")
    for n, (kinds, size) in A_ROLES.items():
        row = rows[n]
        a.need(row["kind"] in kinds and (size is None or row["size"] == size) and
               (n != "esp" or row["sector"] == PAGE), f"Route A GPT differs: {n}")
    return rows


def route_inventory(manifest, rows):
    a.need(manifest["status"] == "EXPERIMENT-NOT-DEVICE-VERIFIED" and
           manifest["layout"]["esp_partuuid"] == rows["esp"]["guid"] and
           manifest["layout"]["root_partuuid"] == rows["linux"]["guid"], "Route A snapshot differs from saved GPT")
    for name, want in a.ASSET_HASHES.items():
        a.match(name, manifest["files"].get(name), want)
    a.need(set(manifest["files"]).issubset(
        set(a.FILE_HASHES) | {a.CONFIG_PATH} |
        {n for n in manifest["files"] if re.fullmatch(r"EFI/ArchErhai/linux-erhai-[A-Za-z0-9._+-]+\.efi", n)}),
        "unexpected Route A payload path")


def limit_read(path, size):
    a.need(0 < a.regular(path).stat().st_size <= size, f"oversized input: {path.name}")
    return path.read_bytes()


def maybe_gzip(raw):
    if not raw.startswith(b"\x1f\x8b"):
        a.need(not raw.startswith((b"\x04\x22\x4d\x18", b"\x02\x21\x4c\x18")),
               "LZ4 boot layout needs separate review")
        return raw, b""
    decoder = zlib.decompressobj(31)
    body = decoder.decompress(raw, LIMIT + 21)
    a.need(decoder.eof and len(body) <= LIMIT + 20, "invalid or oversized gzip payload")
    suffix = decoder.unused_data
    if suffix:
        validate_dtb(suffix)
    return body, suffix


def word(data, offset, width=4):
    return int.from_bytes(data[offset:offset + width], "little")


def validate_dtb(data):
    a.need(len(data) >= 40 and data[:4] == b"\xd0\x0d\xfe\xed" and
           int.from_bytes(data[4:8], "big") == len(data), "invalid DTB extent")


def mu_inventory(data, avb_parse, expected_fd=None, legacy=LEGACY):
    if expected_fd is None:
        expected_fd = a.MU["uefi_sha256"]
    info = avb_parse(data)
    body = data[:info["original_size"]] if info else data
    a.need(len(body) >= PAGE and body[:8] == b"ANDROID!" and word(body,40) == 4 and word(body,20) == 1584,
           "not the reference Android v4 Mu/Android boot image")
    nk, nr, ns = [word(body, i) for i in (8, 12, 1580)]
    end = PAGE + aligned(nk) + aligned(nr) + aligned(ns)
    a.need(nk and end <= len(body) and not any(body[end:]), "boot image extents/trailing bytes differ")
    k, _ = maybe_gzip(body[PAGE:PAGE + nk])
    if k.startswith(b"UNCOMPRESSED_IMG"):
        a.need(word(k,16) == len(k) - 20, "wrong Qualcomm wrapper size")
        k = k[20:]
    sc = legacy["shellcode_bytes"]
    a.need(len(k) >= 64 + sc and k[56:60] == b"ARMd" and word(k,0) == 0x14000010 and
           not (word(k,24,8) & 1), "not the exact Mu/Android first entry (old selector not accepted)")
    a.match("original Android dispatcher", a.sha(k[64:64 + sc]), legacy["shellcode_sha256"])
    fd = word(k,48,8)
    n = legacy["mu_fd_bytes"]
    a.need(fd >= 64 + sc and not fd % 16 and fd + n == len(k) and
           word(k,32,8) == legacy["mu_fd_base"] and word(k,40,8) == n,
           "unexpected embedded Mu firmware region")
    a.match("original Mu FD", a.sha(k[fd:]), expected_fd)
    branch = word(k,4)
    a.need(branch >> 26 == 5 and 64 + sc <= 4 + ((branch & 0x03ffffff) << 2) < fd,
           "original Android entry is outside kernel")
    span = word(k,16,8)
    a.need(64 <= span <= LIMIT, "invalid original Android execution span")
    return {"kernel_bytes": len(k), "image_size": span, "ramdisk_bytes": nr, "avb_digest": info is not None}


def store_bundle(bundle, mem, root, rows):
    a.need(not bundle.is_symlink() and bundle.is_dir(), "need private local macOS bundle directory")
    manifest = record(bundle / "install.json")
    a.need(manifest["format"] == 2 and manifest["version"].removeprefix("v") == "0.12.2" and
           manifest["layout"] in ("macos", "android-macos"), "need a full v0.12.2 dedicated environment manifest")
    a.need(manifest["store_bytes"] == rows["macos"]["size"], "private store does not match saved macos GPT size")
    mem_rules = runpy.run_path(str(root / "tools/erhai-memory.py"))
    obj = record(mem)
    m = mem_rules["physical_layout"](obj["banks"], obj["granted"], obj["reserved"])
    identity = {key: m[key] for key in ("banks", "main", "excluded", "outside")}
    a.match("memory identity", a.sha(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()),
            manifest["memory_sha256"])
    args = {"uefi_esp": ("uefi-esp.img", 16 * MIB), "stage0": ("stage0.bin", 65536),
            "uni_xnu_efi": ("UniXNU.efi", 16 * MIB), "payload": ("BOOT.BIN", 240 * MIB),
            "unixnu_toml": ("unixnu.toml", 64 * 1024), "version": ("VERSION", 64 * 1024)}
    for role, (name, maximum) in args.items():
        p = bundle / name
        entry = manifest["files"][role]
        a.need(p.resolve().is_relative_to(bundle) and entry["name"] == name and
               0 < a.regular(p).stat().st_size == entry["bytes"] <= maximum and HASH.fullmatch(entry["sha256"]),
               f"private bundle metadata mismatch: {role}")
        a.match(role, a.digest(p), entry["sha256"])
    hook = runpy.run_path(str(root / "tools/boot-hook.py"))
    hook["validate_stage0_template"]((bundle / "stage0.bin").read_bytes())
    # Byte-length constrained v2 input, only standalone upstream BootShim.
    raw = (bundle / "uefi-esp.img").read_bytes()
    a.need(len(raw) >= PAGE and raw[:8] == b"ANDROID!" and word(raw,40) == 2 and
           not raw[PAGE:PAGE + 2] == b"\x1f\x8b", "expected upstream uncompressed v2 ESP loader")
    loader = hook["read_uefi_input"](raw)
    validate_dtb(loader["dtb"])
    a.need(hook["STAGE0_META_MAGIC"] not in loader["shim"], "unexpected nested Stage 0")
    a.need(word(loader["shim"],4) == 0 and word(loader["shim"],8,8) == 0 and
           word(loader["shim"],24,8) == 8, "unexpected upstream BootShim entry ABI")
    payload = a.regular(bundle / "BOOT.BIN")
    with payload.open("rb") as stream:
        head = stream.read(16)
    a.need(len(head) == 16 and sum(struct.unpack("<4I", head)) + hook["BUNDLE_HEADER"] == payload.stat().st_size,
           "BOOT.BIN section extents invalid")
    a.app(bundle / "UniXNU.efi")
    version = record(bundle / "VERSION")
    for key in ("version", "disk_bytes", "memory_sha256", "root_code_sha256", "root_inputs_sha256"):
        a.need(version[key] == manifest[key], "private bundle VERSION differs")
    # No other EFI executable or custom default is accepted as the macOS lane.
    cfg = tomllib.loads((bundle / "unixnu.toml").read_text())
    a.need(cfg["boot"]["default"] == "macos", "separate macOS environment has a different default")
    m = [x for x in cfg["entry"] if x.get("id") == "macos"]
    a.need(len(m) == 1 and m[0].get("type") == "xnu" and
           m[0].get("path", "").replace("\\", "/").lstrip("/") == "EFI/DARWIN/BOOT.BIN",
           "unexpected macOS path in dedicated environment")
    return {"shim_bytes": len(loader["shim"]), "shim_sha256": a.sha(loader["shim"]),
            "memory_sha256": manifest["memory_sha256"]}


def placements(mu, shim_bytes, board):
    b = board["boot"]["stage0"]
    route = aligned(max(mu["image_size"], mu["kernel_bytes"]))
    uefi = aligned(route + (64 << 10), 2 << 20)
    end = aligned(uefi + shim_bytes)
    size_max = b["initrd_top"] - b["dtb_window"] - aligned(mu["ramdisk_bytes"]) - b["kernel_load"]
    a.need(0 < route < 1 << 27 and 0 < shim_bytes and end <= size_max, "proposed loads overlap or exceed ABL window")
    return dict(original_limit=route, router_max=64 << 10, shim_offset=uefi, end=end, ceiling=size_max,
                status="source-window only; not a composed or board-qualified boot image")


def audit(x):
    root = x.upstream.resolve()
    board = source(root)
    report = {"macos_enabled": False, "authority": CAPABILITY, "upstream": PIN["commit"], "checks": {}}
    checks = report["checks"]
    if x.observations:
        observed = record(x.observations)
        fn = runpy.run_path(str(a.REPO / "installer/erhai-plan"))
        fn["doctor"](observed)
        a.need(observed.get("active_slot") == "a", "require saved active-slot A observation (no switch will be made)")
        checks["model_and_slot"] = "saved OPD2413/slot-a observation, not runtime authority"
        if x.stock_backup:
            backup = fn["verify_backup"](a.regular(x.stock_backup))
            a.need(backup["slot"] == "a" and backup["device"]["android_build"] == observed["android_build"],
                   "stock backup does not match the reported slot/Android build")
            checks["stock_backup"] = "manifest and all Android boot-triplet digests verified"
    if x.layout:
        rows = geometry(x.layout, board)
        checks["gpt"] = "distinct original ESP, Linux and dedicated macOS volumes; no disk I/O"
        if x.route_manifest:
            route_inventory(record(x.route_manifest), rows)
            checks["route_a_manifest"] = "Route A references and saved GPT match"
    else:
        rows = None
    if x.mu_boot:
        parse = runpy.run_path(str(root / "tools/boot-hook.py"))["parse_avb_footer"]
        mu = mu_inventory(limit_read(x.mu_boot, LIMIT), parse)
        checks["mu_dispatcher"] = mu
    else:
        mu = None
    if x.bundle:
        a.need(rows and x.memory_map, "private bundle audit requires saved GPT and memory map")
        a.need(not x.bundle.is_symlink(), "do not use a symlink as private bundle root")
        parts = store_bundle(x.bundle.resolve(), x.memory_map, root, rows)
        checks["mac_private_bytes"] = parts
        if mu:
            checks["proposed_outer_window"] = placements(mu, parts["shim_bytes"], board)
    report["outcome"] = GAL
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--upstream", type=Path, required=True, help="verified clean macOS v0.12.2 preview source")
    for name in ("observations", "stock-backup", "route-manifest", "mu-boot", "bundle", "memory-map"):
        p.add_argument("--" + name, type=Path)
    p.add_argument("--layout", type=Path, action="append", default=[], help="saved sfdisk JSON per UFS LUN")
    x = p.parse_args()
    try:
        a.need(not x.stock_backup or x.observations, "backup audit needs saved Android observation")
        a.need(not x.route_manifest or x.layout, "route manifest audit needs saved GPT")
        print(json.dumps(audit(x), indent=2))
    except (ValueError, TypeError, KeyError, OSError, zlib.error, subprocess.CalledProcessError,
            struct.error, AttributeError) as error:
        p.exit(1, f"macOS preflight rejected (lane disabled): {error}\n")
    # A successful inspection is still deliberately not a usable menu.
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
