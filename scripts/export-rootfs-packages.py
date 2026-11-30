#!/usr/bin/env python3
"""Export signed package archives from a completed online pacstrap transaction."""

import base64
import hashlib
from pathlib import Path
import sys
import tarfile


def export(root, destination):
    cache = root / "var/cache/pacman/pkg"
    archives = {path.name: path for path in cache.glob("*.pkg.tar.*") if not path.name.endswith(".sig")}
    if not archives:
        raise ValueError(f"no cached package files under {cache}")

    metadata = {}
    for database in sorted((root / "var/lib/pacman/sync").glob("*.db")):
        with tarfile.open(database, "r:*") as tar:
            for member in tar:
                if not member.isfile() or not member.name.endswith("/desc"):
                    continue
                fields = {}
                for block in tar.extractfile(member).read().decode().strip().split("\n\n"):
                    key, _, value = block.partition("\n")
                    fields[key] = value
                filename = fields.get("%FILENAME%")
                if filename in archives and "%SHA256SUM%" in fields:
                    metadata.setdefault(filename, []).append(fields)

    destination.mkdir()
    checksums = []
    for filename, archive in sorted(archives.items()):
        with archive.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        fields = next(
            (entry for entry in metadata.get(filename, []) if entry["%SHA256SUM%"] == digest),
            None,
        )
        if fields is None:
            raise ValueError(f"{filename} does not match a synchronized package database")
        signature = archive.with_name(filename + ".sig")
        signature_bytes = (
            base64.b64decode(fields["%PGPSIG%"], validate=True)
            if fields.get("%PGPSIG%") else signature.read_bytes()
        )
        if not signature_bytes:
            raise ValueError(f"{filename} has no detached signature")
        (destination / filename).hardlink_to(archive)
        (destination / (filename + ".sig")).write_bytes(signature_bytes)
        checksums.append(f"{digest}  {filename}\n")
    (destination / "SHA256SUMS").write_text("".join(checksums))
    print(f"Exported {len(archives)} signed archives")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"Usage: {sys.argv[0]} ROOT DESTINATION")
    try:
        export(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, tarfile.TarError) as error:
        sys.exit(str(error))
