# SPDX-License-Identifier: GPL-2.0-only
"""Read only the pinned Route A release artifacts. Never invoke their installer."""
import ctypes
import hashlib
import os
import json
from pathlib import Path
import stat
import struct
import subprocess
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LOCK = json.loads((REPO / "sources.lock").read_text())
MU, REFIND = LOCK["mu_silicium"], LOCK["refind"]
ANDROID_PATH = "EFI/android/AndroidBootPkg.efi"
ANDROID_SHA256 = "ce8e5905c64f29db15cfaf9f0aebfcd6a1abaae19d4cad9f0c0393f84e586fd5"
PICKER_PATH = "EFI/BOOT/bootaa64.efi"
CONFIG_PATH = "EFI/BOOT/refind.conf"
IMAGE_BYTES = 300 * 1024 * 1024
LOGICAL_SECTOR = 4096


def need(ok, why):
    if not ok:
        raise ValueError(why)


def regular(path):
    need(not path.is_symlink() and path.is_file() and path.stat().st_size > 0,
         f"expected a nonempty regular file: {path}")
    return path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with regular(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def match(label, got, expected):
    need(got == expected, f"{label}: SHA-256 mismatch")


def app(path):
    with regular(path).open("rb") as f:
        head = f.read(64)
        need(len(head) == 64 and head[:2] == b"MZ", f"not PE: {path}")
        f.seek(struct.unpack_from("<I", head, 60)[0])
        pe = f.read(94)
    need(len(pe) == 94 and pe[:6] == b"PE\0\0\x64\xaa" and pe[24:26] == b"\x0b\x02" and
         pe[92:94] == b"\x0a\x00", f"not an ARM64 PE32+ EFI application: {path}")


def run(*args):
    subprocess.run(args, check=True)


def read(*args):
    return subprocess.check_output(args)


def publish_new(source, destination):
    # Linux-only project. Rename the completely checked directory without
    # replacing even a concurrently created empty destination.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def fat_geometry(image):
    with regular(image).open("rb") as f:
        bpb = f.read(512)
    need(len(bpb) == 512 and bpb[510:512] == b"\x55\xaa", "missing FAT boot sector")
    sector, cluster, reserved, fats, roots, sectors16 = struct.unpack_from("<HBHBHH", bpb, 11)
    total, fat_sectors = struct.unpack_from("<II", bpb, 32)
    need(sector == LOGICAL_SECTOR and cluster == 1 and reserved and fats == 2 and
         roots == sectors16 == 0 and image.stat().st_size == IMAGE_BYTES and
         0 <= IMAGE_BYTES - total * sector < 16 * sector and fat_sectors > 0 and
         total - reserved - fats * fat_sectors >= 65525, "unexpected 300 MiB / 4 KiB FAT32 geometry")
    return {"bytes": image.stat().st_size, "sector": sector, "clusters": total - reserved - fats * fat_sectors}


ASSET_HASHES = {
    PICKER_PATH: REFIND["efi_sha256"],
    ANDROID_PATH: ANDROID_SHA256,
}

ICON_SOURCE = "EFI/BOOT/themes/refind-theme-regular/icons/128-48"
ICONS = {
    "os_arch.png": "5eb8d3a434c082558cfc44256b1a3f4a8318cdd759756e4b08e74dbfcfe5243e",
    "os_linux.png": "7051e21a1965ba94432061c0ee26ba2b8e54726fe7c49725dd15f48a68a4e992",
    "os_android.png": "074045dca39233702d0555834ec3231fbd54a4833cdcdf38c9b92a66e140d94b",
    "os_unknown.png": "4b5f6383d8272bc19c4a84fa4baba3bbe5284dabbcb14f71c4545082c6198084",
    "func_reset.png": "c00850abe1ecd23d7b8bcaa4c7aed6969eb15c86843bd08aea875811693e3773",
    "func_shutdown.png": "b1a7fd4711d273065f192906458965c0c78251c3181928ba4116dcf0d311c6c5",
    "selection-big.png": "32ae4c4d189a7b5db74bdc9db6a5ebd696d68b0865a113cd5b40409ba0a904ee",
    "selection-small.png": "1c6fe6713a7541215f53077d031c9888a1451808386a364d78859894e1933ed0",
}
FILE_HASHES = {**ASSET_HASHES, **{"EFI/BOOT/icons/" + n: h for n, h in ICONS.items()}}



def zip_member(bundle, name, limit):
    items = [i for i in bundle.infolist() if i.filename == name]
    need(len(items) == 1, f"missing/duplicate locked member: {name}")
    info, = items
    need(0 < info.file_size <= limit and not stat.S_ISLNK(info.external_attr >> 16), f"invalid {name}")
    return bundle.read(info)


def acquire(installer, bootpatch, out):
    """Extract known bytes from supplied ZIPs only. No decompressed system image."""
    match("Omarchy installer", digest(installer), REFIND["installer_sha256"])
    match("Omarchy bootpatch", digest(bootpatch), MU["bundle_sha256"])
    with ZipFile(installer) as full, ZipFile(bootpatch) as patch:
        for name, want in ((MU["uefi_file"], MU["uefi_sha256"]), ("Mu-erhai.img", MU["image_sha256"])):
            match("installer " + name, sha(zip_member(full, name, 4 << 20)), want)
            match("bootpatch " + name, sha(zip_member(patch, name, 4 << 20)), want)
        esp = zip_member(full, "esp.img.zst", 8 << 20)
    match("stock esp.img.zst", sha(esp), REFIND["esp_zstd_sha256"])
    (out / "stock-esp.img.zst").write_bytes(esp)
    reference = out / "stock-esp.img"
    run("zstd", "-q", "-d", "-o", reference, "--", out / "stock-esp.img.zst")
    fat_geometry(reference)
    match("stock rEFInd config", sha(read("mcopy", "-i", reference, "::/" + CONFIG_PATH, "-")),
          REFIND["config_sha256"])
    for name, want in FILE_HASHES.items():
        source = name if name in ASSET_HASHES else f"{ICON_SOURCE}/{Path(name).name}"
        data = read("mcopy", "-i", reference, "::/" + source, "-")
        match(name, sha(data), want)
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        if name in ASSET_HASHES:
            app(p)
