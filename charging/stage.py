#!/usr/bin/env python3
"""Stage the UFCS protocol alongside Denial drivers in a disposable Perpetua worktree."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DONOR = "e87020348141086978e542fcd9661fbf4359e82a"
BASE = "0c4e7e76fc3d54fdea38b6994f89443a24aa73b8"


def fetch(entry):
    _, _, expected, name = entry.split()
    url = f"https://raw.githubusercontent.com/yzddmr6/linux-sm8750/{DONOR}/{name}"
    data = subprocess.check_output(["curl", "-fsSL", "--retry", "3", url])
    digest = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    if digest != expected:
        raise ValueError(f"unexpected Ubuntu source {name}")
    return name, data


def stage(root):
    lock = json.loads((HERE.parent / "sources.lock").read_text())
    if lock["perpetua_kernel"]["commit"] != BASE or lock["ubuntu_kernel"]["commit"] != DONOR:
        raise ValueError("review charging integration before changing either kernel pin")
    entries = (HERE / "ubuntu.files").read_text().splitlines()
    for entry in entries:
        name = Path(entry.split()[3])
        if ".." in name.parts or not name.is_relative_to("drivers/power/supply/ufcs"):
            raise ValueError(f"refusing non-UFCS donor file {name}")
    if (root / "drivers/power/supply/ufcs").exists():
        raise ValueError("review native UFCS before importing a second stack")
    with ThreadPoolExecutor(6) as pool:
        files = dict(pool.map(fetch, entries))
    for name, data in files.items():
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    for header in ("erhai_ufcs.h", "erhai_ufcs.inc"):
        shutil.copyfile(HERE / header, root / "drivers/power/supply" / header)
    subprocess.run(["git", "apply", HERE / "denial.patch"], cwd=root, check=True)


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve())
