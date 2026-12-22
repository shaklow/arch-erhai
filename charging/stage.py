#!/usr/bin/env python3
"""Stage only the audited Ubuntu files in a disposable Perpetua worktree."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DONOR = "e87020348141086978e542fcd9661fbf4359e82a"
BASE = "40fbc179b46408a641dc7392c8b9a828f4b75370"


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
    with ThreadPoolExecutor(6) as pool:
        files = dict(pool.map(fetch, (HERE / "ubuntu.files").read_text().splitlines()))
    for name, data in files.items():
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    for header in ("erhai_plc.h", "erhai_thermal.h", "erhai_floor.h"):
        shutil.copyfile(HERE / header, root / "drivers/power/supply" / header)
    for patch in ("ubuntu-plc.patch", "cooling.patch", "floor.patch", "service-ready.patch"):
        subprocess.run(["git", "apply", HERE / patch], cwd=root, check=True)



if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve())
