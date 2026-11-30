#!/usr/bin/env python3
"""Verify the local Omarchy boot patch and compressed ESP from sources.lock."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile
import zlib


def check_digest(name, actual, expected):
    if actual != expected:
        raise ValueError(f"{name} does not match the locked SHA-256")
    print(f"{actual}  {name}")


def verify_file(path, expected):
    if not path.is_file():
        raise ValueError(f"{path} must be a regular file")
    with path.open("rb") as handle:
        check_digest(path, hashlib.file_digest(handle, "sha256").hexdigest(), expected)


def verify_efi(name, data):
    pe_offset = int.from_bytes(data[0x3C:0x40], "little")
    if data[:2] != b"MZ" or data[pe_offset:pe_offset + 6] != b"PE\0\0\x64\xaa":
        raise ValueError(f"{name} is not an ARM64 PE executable")


def verify_embedded_firmware(image, firmware):
    page_size = 4096  # Android boot header v4 uses a fixed page size.
    if len(image) < page_size or image[:8] != b"ANDROID!" or int.from_bytes(image[40:44], "little") != 4:
        raise ValueError("Mu-erhai.img must contain an Android v4 boot header")
    kernel_size = int.from_bytes(image[8:12], "little")
    if not 0 < kernel_size <= len(image) - page_size:
        raise ValueError("Mu-erhai.img has an invalid kernel size")

    gzip = zlib.decompressobj(16 + zlib.MAX_WBITS)
    kernel = gzip.decompress(image[page_size:page_size + kernel_size], len(firmware) + page_size)
    dtb = gzip.unused_data
    offset = kernel.find(firmware)
    if not gzip.eof or offset < 0:
        raise ValueError("Mu-erhai.img does not embed the verified firmware")
    if dtb[:4] != b"\xd0\x0d\xfe\xed" or int.from_bytes(dtb[4:8], "big") != len(dtb):
        raise ValueError("Mu-erhai.img lacks the appended DTB")
    print(f"Mu-erhai.img embeds the locked firmware at gzip output offset {offset} and appends a DTB")


def verify_boot_reference(bootpatch, esp, lock):
    firmware = lock["mu_silicium"]
    refind = lock["refind"]
    verify_file(bootpatch, firmware["bundle_sha256"])
    verify_file(esp, refind["esp_zstd_sha256"])

    with ZipFile(bootpatch) as bundle:
        fd = bundle.read(firmware["uefi_file"])
        image = bundle.read("Mu-erhai.img")
    check_digest(firmware["uefi_file"], hashlib.sha256(fd).hexdigest(), firmware["uefi_sha256"])
    check_digest("Mu-erhai.img", hashlib.sha256(image).hexdigest(), firmware["image_sha256"])
    verify_embedded_firmware(image, fd)

    required_paths = (
        (refind["efi_path"], refind["efi_sha256"]),
        ("EFI/BOOT/refind.conf", refind["config_sha256"]),
        ("EFI/BOOT/drivers/ext4_aa64.efi", refind["ext4_driver_sha256"]),
        ("EFI/BOOT/drivers/btrfs_aa64.efi", None),
        ("EFI/android/AndroidBootPkg.efi", None),
    )
    with tempfile.TemporaryDirectory(prefix="erhai-esp-") as work:
        image = Path(work) / "esp.img"
        subprocess.run(["zstd", "-q", "-d", "-o", image, "--", esp], check=True)
        for name, expected in required_paths:
            contents = subprocess.check_output(["mcopy", "-i", image, f"::/{name}", "-"])
            if name.lower().endswith(".efi"):
                verify_efi(name, contents)
            digest = hashlib.sha256(contents).hexdigest()
            if expected:
                check_digest(name, digest, expected)
            else:
                print(f"{digest}  {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bootpatch", type=Path, help="locked erhai-bootpatch.zip")
    parser.add_argument("esp", type=Path, help="locked compressed ESP image from the installer")
    args = parser.parse_args()
    lock_path = Path(__file__).resolve().parents[1] / "sources.lock"
    try:
        verify_boot_reference(args.bootpatch, args.esp, json.loads(lock_path.read_text()))
    except (BadZipFile, KeyError, OSError, ValueError, subprocess.CalledProcessError, zlib.error) as error:
        parser.exit(1, f"verify-boot-reference: {error}\n")


if __name__ == "__main__":
    main()
