#!/usr/bin/env python3
"""Inspect a minimal Erhai root filesystem archive without extracting it."""

import argparse
from pathlib import Path, PurePosixPath
import subprocess
import tarfile


def verify(archive):
    required = {
        "./usr/bin/pacman", "./usr/bin/systemctl", "./usr/bin/sudo",
        "./usr/bin/NetworkManager", "./usr/bin/sshd", "./etc/shadow",
        "./etc/machine-id", "./etc/pacman.d/mirrorlist",
        "./etc/systemd/system/multi-user.target.wants/NetworkManager.service",
    }
    found = set()
    with subprocess.Popen(["zstd", "-dc", "--", archive], stdout=subprocess.PIPE) as decoder:
        with tarfile.open(fileobj=decoder.stdout, mode="r|") as tar:
            for member in tar:
                name = member.name
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or member.isdev():
                    raise ValueError(f"invalid archive entry {name}")
                if name == "./etc/pacman.d/gnupg" or name.startswith("./etc/ssh/ssh_host_"):
                    raise ValueError(f"unexpected generated key material {name}")
                if name not in required:
                    continue
                if name in found:
                    raise ValueError(f"duplicate archive entry {name}")
                found.add(name)
                if name.endswith("/NetworkManager.service"):
                    if not member.issym() or not member.linkname.endswith("/NetworkManager.service"):
                        raise ValueError("invalid NetworkManager enablement link")
                    continue
                if not member.isfile() or member.uid != 0:
                    raise ValueError(f"invalid type or owner for {name}")
                if name == "./usr/bin/pacman":
                    elf = tar.extractfile(member).read(20)
                    if elf[:6] != b"\x7fELF\x02\x01" or elf[18:20] != b"\xb7\x00":
                        raise ValueError("pacman is not a little-endian AArch64 binary")
                if name == "./usr/bin/sudo" and not member.mode & 0o4000:
                    raise ValueError("sudo is missing its setuid bit")
                if name == "./etc/shadow":
                    root = next(
                        line.split(b":")[1] for line in tar.extractfile(member) if line.startswith(b"root:")
                    )
                    if not root.startswith((b"!", b"*")):
                        raise ValueError("root account has an enabled password")
                if name == "./etc/machine-id" and member.size:
                    raise ValueError("archive contains a machine ID")
        # The tar reader stops at the end-of-archive marker. Drain padding so
        # zstd still validates the complete compressed stream.
        while decoder.stdout.read(65536):
            pass
        if decoder.wait():
            raise ValueError("zstd could not validate the archive")
    if missing := required - found:
        raise ValueError("missing archive entries: " + ", ".join(sorted(missing)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        verify(args.archive)
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Verified minimal AArch64 root filesystem: {args.archive}")
