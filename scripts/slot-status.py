#!/usr/bin/env python3
"""Read OPD2413 Qualcomm A/B boot attributes without changing the boot slot."""
import json
from pathlib import Path
import re
import subprocess
import sys


def decode(attrs):
    """Denial Phonewave services/boot/slot-success, Qualcomm GPT convention."""
    bits = set()
    for field in attrs.split():
        if field.startswith("GUID:"):
            bits.update(map(int, field[5:].split(",")))
    retries = sum(1 << (bit - 51) for bit in (51, 52, 53) if bit in bits)
    return (f"active={int(50 in bits)} successful={int(54 in bits)} "
            f"retry-count={retries} unbootable={int(55 in bits)}")


def inspect(label):
    node = Path("/dev/disk/by-partlabel", label).resolve(strict=True)
    disk = subprocess.check_output(["lsblk", "-ndo", "PKNAME", node], text=True).strip()
    if not re.fullmatch("sd[a-z]+", disk):
        raise ValueError(f"{label}: unexpected UFS parent {disk!r}")
    table = json.loads(subprocess.check_output(["sfdisk", "--json", "/dev/" + disk]))["partitiontable"]
    if table["label"] != "gpt":
        raise ValueError(f"{disk}: expected GPT")
    part, = [p for p in table["partitions"] if p.get("name") == label]
    if Path(part["node"]) != node:
        raise ValueError(f"{label}: device mismatch")
    return decode(part.get("attrs", ""))


if __name__ == "__main__":
    try:
        for name in ("boot_a", "boot_b"):
            print(name, inspect(name))
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"slot-status: {exc}")
