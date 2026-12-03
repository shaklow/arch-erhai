#!/usr/bin/env python3
"""Check the pinned OPD2413 firmware inventory and stage a local package."""

import hashlib
import json
from pathlib import Path
import shutil
import sys

MANIFEST_SHA256 = "7fb5ac8417023e93c567343ea8d59ecb6b44686b3d951c17af1286ca84ffae0f"


def checked_files(manifest_path, firmware):
    manifest = manifest_path.read_bytes()
    if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA256:
        raise ValueError("use the firmware manifest from Ubuntu Erhai v0.12.2")
    firmware = firmware.resolve(strict=True)
    files = []
    for entry in json.loads(manifest)["files"]:
        install = Path(entry["install"])
        if install.is_absolute() or ".." in install.parts:
            raise ValueError(f"invalid install path: {install}")
        source = (firmware / install).resolve(strict=True)
        if not source.is_relative_to(firmware) or not source.is_file():
            raise ValueError(f"invalid firmware file: {install}")
        with source.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if source.stat().st_size != entry["size"] or digest != entry["sha256"]:
            raise ValueError(f"firmware does not match the manifest: {install}")
        files.append((source, install))
    return files


def stage(packaging, destination):
    files = checked_files(packaging / "firmware-manifest.json", packaging / "firmware")
    for source, install in files:
        target = destination / install
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(0o644)
    print(f"Staged {len(files)} verified Erhai firmware files")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"Usage: {sys.argv[0]} UBUNTU_PACKAGING_DIRECTORY FIRMWARE_DESTINATION")
    try:
        if sys.argv[1] == "--installed-paths":
            firmware = Path("/usr/lib/firmware")
            for _, install in checked_files(Path(sys.argv[2]), firmware):
                print(firmware / install)
        else:
            stage(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
