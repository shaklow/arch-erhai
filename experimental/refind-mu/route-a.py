#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Plan and build a private, offline Mu + native rEFInd dual-boot test ESP."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import stat
import struct
import subprocess
import tempfile
import uuid
from zipfile import BadZipFile

import assets as a

REPO = a.REPO
PLAN = runpy.run_path(str(REPO / "installer/erhai-plan"))
STABLE, TESTING = "linux-erhai", "linux-erhai-testing"
LABELS = {STABLE: "Arch stable", TESTING: "Arch testing"}
DIRECTORY = "EFI/ArchErhai"
STATUS = "EXPERIMENT-NOT-DEVICE-VERIFIED"
HEADROOM = 16 * 1024 * 1024
RELEASE = re.compile(r"[0-9][a-zA-Z0-9._+-]{0,62}")
SHA256 = re.compile(r"[a-f0-9]{64}")


def guid(value):
    result = uuid.UUID(value)
    if not result.int or str(result) != value.lower():
        raise ValueError("use a canonical nonzero GPT PARTUUID")
    return result


def layout(observations, layouts, root_id, esp_id):
    a.need(root_id != esp_id, "root and ESP PARTUUID must differ")
    PLAN["doctor"](json.loads(a.regular(observations).read_text()))
    for record in layouts:
        a.regular(record)
    selected = PLAN["find_planned_partitions"](layouts, root_id, esp_id)
    a.need(selected["root"]["name"] == "linux" and selected["esp"]["name"] == "esp",
           "expected existing reference GPT labels linux and esp; not a UniXNU layout")
    # Confirm the BPB geometry matches the selected target, not just the size.
    records = [t for p in layouts for t in
               [json.loads(p.read_text())["partitiontable"]] if
               any(uuid.UUID(x["uuid"]) == esp_id for x in t["partitions"])]
    a.need(len(records) == 1 and records[0]["sectorsize"] == a.LOGICAL_SECTOR and
           selected["esp"]["size_bytes"] == a.IMAGE_BYTES, "reference ESP requires exactly 300 MiB and 4096-byte sectors")
    return {"status": STATUS, "root_partuuid": str(root_id), "esp_partuuid": str(esp_id),
            "root_fstype": "ext4", "planned": selected}


def accept_root(root):
    a.need(root != Path("/") and not root.is_relative_to(REPO) and root.is_dir(), "use an offline Arch root outside the repository")
    # Explicitly reject known UniXNU layouts and automation on the test root.
    signs = ["etc/erhai/boot-mode", "boot/.erhai-unixnu", "usr/bin/boot-switch",
             "usr/share/libalpm/hooks/95-erhai-install-uki.hook"]
    a.need(not any((root / x).exists() or (root / x).is_symlink() for x in signs),
           "snapshot contains boot-management hooks or a UniXNU layout")


def inside(root, relative):
    path = root / relative
    a.need(path.is_relative_to(root) and path == path.resolve(), f"linked snapshot input: {relative}")
    return a.regular(path)


def safe_module(name):
    p = PurePosixPath(name)
    a.need(p.parts[:1] == ("kernel",) and ".." not in p.parts and name == p.as_posix(),
           "unexpected path in module inventory")
    return str(p)


def boot_inputs(root, slot, initrd):
    series_file = inside(root, "usr/lib/erhai/series/" + slot)
    release = series_file.read_text().strip()
    a.need(RELEASE.fullmatch(release), f"invalid {slot} release")
    kernel = Path("usr/lib/erhai/kernels") / release
    modules = Path("usr/lib/modules") / release
    vmlinuz = inside(root, kernel / "Image")
    dtb = inside(root, kernel / "sm8750-erhai.dtb")
    a.app(vmlinuz)
    want = {"oneplus,erhai", "qcom,sm8750"}
    compat = a.read("fdtget", dtb, "/", "compatible").decode().split()
    a.need(want.issubset(compat), "wrong board DTB")
    a.need(inside(root, kernel / "kernelrelease").read_text().strip() == release,
           "kernel release metadata disagrees")
    cfg = set(inside(root, kernel / "config").read_text().splitlines())
    required = {"EFI", "EFI_STUB", "BLK_DEV_INITRD", "SCSI_UFS_QCOM", "EXT4_FS"}
    a.need(all(f"CONFIG_{x}=y" in cfg for x in required), "kernel does not include built-in Erhai boot support")
    inside(root, modules / "modules.dep.bin")
    checksums = {}
    for line in inside(root, kernel / "modules.sha256").read_text().splitlines():
        value, sep, name = line.partition("  ")
        name = safe_module(name)
        a.need(sep and SHA256.fullmatch(value) and name not in checksums, "invalid module checksum list")
        path = inside(root, modules / name)
        a.match(name, a.digest(path), value)
        checksums[name] = value
    deps = set()
    for line in inside(root, modules / "modules.dep").read_text().splitlines():
        mod, sep, after = line.partition(":")
        a.need(sep and mod in checksums and mod not in deps and all(n in checksums for n in after.split()),
               "module dependency index does not match checksum list")
        deps.add(mod)
    a.need(deps and deps == checksums.keys(), "incomplete module inventory")
    actual = {p.relative_to(root / modules).as_posix() for p in
              (root / modules / "kernel").rglob("*.ko*") if p.is_file()}
    a.need(actual == deps, "unused or stale modules in the installed release")
    a.regular(initrd)
    cpio = set(a.read("lsinitcpio", initrd).decode().splitlines())
    a.need("init" in cpio and f"usr/lib/modules/{release}/" in cpio, "initramfs lacks init or matching module ABI")
    wrong = {p.split("/")[3] for p in cpio if p.startswith("usr/lib/modules/") and len(p.split("/")) > 4} - {release}
    a.need(not wrong, "initramfs mixes module ABIs")
    return {"release": release, ".linux": vmlinuz, ".dtb": dtb, ".initrd": initrd,
            "modules": inside(root, kernel / "modules.sha256")}


def chosen_rows(stable, testing):
    entries = {STABLE: stable}
    if testing is not None:
        a.need(testing["release"] != stable["release"], "stable and testing use same kernel release")
        entries[TESTING] = testing
    return entries


def uki_path(series, row):
    release = row["release"]
    a.need(series in LABELS and RELEASE.fullmatch(release), "invalid UKI filename")
    return f"{DIRECTORY}/{series}-{release}.efi"


def menu(entries):
    # No scanning or previous-boot default. This config is the only menu source.
    text = ('# Arch Erhai Route A experiment. Not device-validated.\n'
            'scanfor manual\ntimeout 0\nuse_nvram false\nhideui editor,badges\n'
            'showtools reboot,shutdown\nrotation 3\nenable_touch\n'
            'icons_dir icons\nbig_icon_size 128\nsmall_icon_size 48\n'
            'default_selection "Arch stable"\n')
    for name, row in entries.items():
        icon = "os_arch.png" if name == STABLE else "os_linux.png"
        text += (f'\nmenuentry "{LABELS[name]}" {{\n'
                 rf'    icon \EFI\BOOT\icons\{icon}' '\n'
                 f'    loader \\{uki_path(name, row).replace("/", chr(92))}\n}}\n')
    text += ('\nmenuentry "Android" {\n' r'    icon \EFI\BOOT\icons\os_android.png' '\n'
             '    loader \\EFI\\android\\AndroidBootPkg.efi\n}\n')
    return text


def command_line(plan):
    return f'root=PARTUUID={plan["root_partuuid"]} rootwait rw rootfstype=ext4 mem_sleep_default=s2idle'


def inspect(image, row, options):
    a.app(image)
    sections = json.loads(a.read("ukify", "inspect", image, "--json=short"))
    a.need(not ({".dtbauto", ".profile"} & sections.keys()), "unexpected UKI DTB override or profiles")
    for section in (".linux", ".dtb", ".initrd"):
        a.match(section, sections[section]["sha256"], a.digest(row[section]))
    for section, want in ((".uname", row["release"]), (".cmdline", options)):
        a.need(sections[section]["text"].rstrip("\0\n") == want, f"{section} mismatch")


def file_manifest(inside_dir):
    result = {}
    for p in sorted(inside_dir.rglob("*")):
        a.need(not p.is_symlink(), "symlinks are not permitted in a staged ESP")
        if stat.S_ISDIR(p.stat().st_mode):
            continue
        result[p.relative_to(inside_dir).as_posix()] = a.digest(p)
    return result


def reference():
    return {"omarchy_release": "4.5.0", "installer": a.REFIND["installer_sha256"],
            "esp_zstd": a.REFIND["esp_zstd_sha256"], "bootpatch": a.MU["bundle_sha256"],
            "mu_fd": a.MU["uefi_sha256"], "mu_boot_image": a.MU["image_sha256"], **a.FILE_HASHES}


def verify(out, plan, rows, stub):
    a.need(not out.is_symlink(), "no linked stage")
    a.app(stub)
    report = json.loads(a.regular(out / "manifest.json").read_text())
    image = out / "route-a-NOT-FOR-DEVICE.img"
    tree = out / "ESP"
    a.need({p.name for p in out.iterdir()} == {"manifest.json", image.name, tree.name} and not tree.is_symlink(),
           "unexpected output inventory")
    want = set(a.FILE_HASHES) | {a.CONFIG_PATH, *(uki_path(s, r) for s, r in rows.items())}
    files = file_manifest(tree)
    a.need(files.keys() == want, "extra or missing ESP files")
    for name, expected in a.FILE_HASHES.items():
        a.match(name, files[name], expected)
        if name in a.ASSET_HASHES:
            a.app(tree / name)
    a.need((tree / a.CONFIG_PATH).read_text() == menu(rows), "manual menu differs")
    a.need(sum((tree / p).stat().st_size for p in files) + HEADROOM < a.IMAGE_BYTES,
           "not enough ESP headroom")
    # Check individual copies and the full FAT inventory (including hidden files).
    geom = a.fat_geometry(image)
    a.run("fsck.fat", "-n", image)
    directories = {str(p) for s in want for p in PurePosixPath(s).parents if str(p) != "."}
    listing = a.read("mdir", "-i", image, "-a", "-/", "-b", "::/").decode().splitlines()
    listed = {x.removeprefix("::/").rstrip("/").casefold() for x in listing if x.startswith("::/")}
    a.need(listed == {s.casefold() for s in want | directories}, f"unexpected FAT tree: {sorted(listed)}")
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, want_sha) in enumerate(files.items()):
            check = Path(tmp) / str(i)
            a.run("mcopy", "-i", image, f"::/{name}", check)
            a.match(name, a.digest(check), want_sha)
    options = command_line(plan)
    for s, r in rows.items():
        inspect(tree / uki_path(s, r), r, options)
    a.need(report == make_report(plan, rows, stub, files, image, geom), "stale or modified provenance record")


def make_report(plan, rows, stub, files, image, geometry):
    return {"status": STATUS, "layout": plan, "reference": reference(), "stub": a.digest(stub),
            "inputs": {series: {k: a.digest(v) if isinstance(v, Path) else v for k, v in row.items()}
                       for series, row in rows.items()}, "image_sha256": a.digest(image),
            "fat": geometry, "files": files}


def build(out, plan, rows, stub, installer, bootpatch):
    a.need(not out.exists() and not out.is_symlink() and not out.resolve().is_relative_to(REPO),
           "use a new output directory outside Arch Erhai")
    a.app(stub)
    with tempfile.TemporaryDirectory(prefix=".route-a-", dir=out.parent) as tmp:
        work = Path(tmp)
        a.acquire(installer, bootpatch, work)
        bundle = work / "bundle"
        tree = bundle / "ESP"
        (tree / DIRECTORY).mkdir(parents=True)
        for name in a.FILE_HASHES:
            dst = tree / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(work / name, dst)
        (tree / a.CONFIG_PATH).write_text(menu(rows))
        for s, r in rows.items():
            image = tree / uki_path(s, r)
            a.run("ukify", "build", "--config=/dev/null", "--efi-arch", "aa64", "--stub", stub,
                  "--linux", r[".linux"], "--devicetree", r[".dtb"], "--initrd", r[".initrd"],
                  "--uname", r["release"], "--cmdline", command_line(plan),
                  "--os-release", "@" + str(REPO / "boot/uki/os-release"), "--output", image)
        files = file_manifest(tree)
        a.need(sum((tree / p).stat().st_size for p in files) + HEADROOM < a.IMAGE_BYTES,
               "UKIs do not leave enough free space on the reference ESP")
        esp = bundle / "route-a-NOT-FOR-DEVICE.img"
        with esp.open("xb") as f:
            f.truncate(a.IMAGE_BYTES)
        a.run("mkfs.fat", "-F", "32", "-S", str(a.LOGICAL_SECTOR), "-s", "1", "-n", "ERHAI_ESP", esp)
        a.run("mcopy", "-s", "-i", esp, tree / "EFI", "::/")
        report = make_report(plan, rows, stub, files, esp, a.fat_geometry(esp))
        (bundle / "manifest.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        verify(bundle, plan, rows, stub)
        a.publish_new(bundle, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--observations", type=Path, required=True, help="saved OPD2413 Android identity JSON")
    shared.add_argument("--layout", type=Path, required=True, action="append", help="saved GPT JSON (repeat per LUN)")
    shared.add_argument("--root-partuuid", type=guid, required=True)
    shared.add_argument("--esp-partuuid", type=guid, required=True)
    packed = argparse.ArgumentParser(add_help=False)
    packed.add_argument("--snapshot", type=lambda p: Path(p).resolve(), required=True)
    packed.add_argument("--stable-initrd", type=Path, required=True)
    packed.add_argument("--testing-initrd", type=Path, help="explicitly exposes an installed testing kernel")
    packed.add_argument("--stub", type=Path, required=True)
    packed.add_argument("--out", type=Path, required=True)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("plan", parents=[shared])
    build_parser = sub.add_parser("build", parents=[shared, packed])
    build_parser.add_argument("--installer", type=Path, required=True)
    build_parser.add_argument("--bootpatch", type=Path, required=True)
    sub.add_parser("verify", parents=[shared, packed])
    x = parser.parse_args()
    try:
        plan = layout(x.observations, x.layout, x.root_partuuid, x.esp_partuuid)
        if x.action == "plan":
            print(json.dumps(plan, indent=2))
            return
        accept_root(x.snapshot)
        a.need(not x.out.resolve().is_relative_to(x.snapshot), "output must be outside snapshot")
        stable = boot_inputs(x.snapshot, STABLE, x.stable_initrd)
        testing = boot_inputs(x.snapshot, TESTING, x.testing_initrd) if x.testing_initrd else None
        rows = chosen_rows(stable, testing)
        if x.action == "build":
            build(x.out, plan, rows, x.stub, x.installer, x.bootpatch)
        else:
            verify(x.out, plan, rows, x.stub)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, BadZipFile, struct.error, subprocess.CalledProcessError) as e:
        parser.exit(1, f"Route A rejected: {e}\n")
    print("Experimental offline ESP verified. No device was accessed or modified.")


if __name__ == "__main__":
    main()
