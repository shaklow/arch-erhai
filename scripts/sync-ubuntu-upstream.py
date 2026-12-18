#!/usr/bin/env python3
"""Check Perpetua and Ubuntu firmware independently for the daily sync job."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess


UBUNTU = "yzddmr6/onepluspad-2pro-mainline"
KERNEL = "denialwm/linux-perpetua"
REQUIRED_FIRMWARE = {
    "qca/gngbtfw20.mbn", "qca/gngbtnv20.bin", "novatek/nt36536-xn242.bin",
    "awinic/erhai/aw88261_acf.bin",
    *(f"qcom/sm8750/erhai/{name}" for name in (
        "adsp.mdt", "adsp_dtb.mdt", "cdsp.mdt", "cdsp_dtb.mdt", "soccp.mbn",
        "gen80000_zap.mbn", "vpu35_4v.mbn",
    )),
}
REPO = Path(__file__).resolve().parents[1]


def github(resource):
    return json.loads(subprocess.check_output(["gh", "api", resource]))


def file_at(repo, name, revision):
    data = github(f"repos/{repo}/contents/{name}?ref={revision}")
    if data["encoding"] != "base64":
        raise ValueError(f"unexpected file encoding for {name}")
    return base64.b64decode(data["content"])


def version(tag):
    if not re.fullmatch(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", tag):
        raise ValueError(f"unsupported Ubuntu Erhai release tag {tag}")
    return tuple(map(int, tag[1:].split(".")))


def commit_sha(value):
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError(f"invalid commit SHA {value}")
    return value


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def replace_one(content, pattern, replacement):
    updated, count = re.subn(pattern, lambda _: replacement, content, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"expected exactly one match for {pattern}")
    return updated


def firmware_files(root, lock, tag):
    commit = commit_sha(github(f"repos/{UBUNTU}/commits/{tag}")["sha"])
    manifest = file_at(UBUNTU, "packaging/firmware-manifest.json", commit)
    firmware = json.loads(manifest)["files"]
    paths = {entry["install"] for entry in firmware}
    if not REQUIRED_FIRMWARE <= paths or len(paths) != len(firmware):
        raise ValueError("review the changed firmware layout before adopting it")
    if any(not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) for entry in firmware):
        raise ValueError("invalid firmware hashes")

    lock["ubuntu_firmware"].update(ref=tag, commit=commit, manifest_sha256=checksum(manifest))

    firmware_stager = "packages/erhai-firmware-local/stage-firmware.py"
    firmware_recipe = "packages/erhai-firmware-local/PKGBUILD"
    read = lambda name: (root / name).read_text()
    stager = replace_one(read(firmware_stager), r'^MANIFEST_SHA256 = "[0-9a-f]{64}"$',
                         f'MANIFEST_SHA256 = "{checksum(manifest)}"')
    stager = replace_one(stager, r"use the firmware manifest from Ubuntu Erhai v[0-9.]+",
                         f"use the firmware manifest from Ubuntu Erhai {tag}")
    recipe = replace_one(read(firmware_recipe), r"^pkgver=[0-9.]+$", f"pkgver={tag[1:]}")
    recipe = replace_one(recipe, r"^pkgrel=[0-9]+$", "pkgrel=1")
    recipe = replace_one(recipe, r"local v[0-9.]+ packaging directory", f"local {tag} packaging directory")
    recipe = replace_one(recipe, checksum(read(firmware_stager).encode()), checksum(stager.encode()))
    return {firmware_stager: stager, firmware_recipe: recipe}


def kernel_files(root, pin, tip):
    if tip == pin["commit"]:
        return {}
    makefile = file_at(KERNEL, "Makefile", tip).decode()
    parts = dict(re.findall(r"^(VERSION|PATCHLEVEL|SUBLEVEL|EXTRAVERSION)\s*=[ \t]*(.*)$",
                            makefile, re.M))
    release = ".".join(parts[k] for k in ("VERSION", "PATCHLEVEL", "SUBLEVEL"))
    previous = pin["base_version"]
    if (parts["EXTRAVERSION"] or version("v" + release) < version("v" + previous)
            or pin["ref"] != "perpetua/v" + release.rsplit(".", 1)[0]):
        raise ValueError("review the new Perpetua baseline manually")
    path = "packages/linux-erhai/PKGBUILD"
    recipe = (root / path).read_text()
    if release == previous:
        rel = int(re.search(r"^pkgrel=(\d+)$", recipe, re.M)[1]) + 1
    else:
        base = commit_sha(github(f"repos/gregkh/linux/commits/v{release}")["sha"])
        comparison = github(f"repos/{KERNEL}/compare/{base}...{tip}?per_page=1")
        if comparison["status"] not in ("identical", "ahead"):
            raise ValueError("stable release is not an ancestor of the new kernel")
        pin.update(base=base, base_version=release)
        rel = 1
    charge = "charging/stage.py"
    review = replace_one((root / charge).read_text(), '^BASE = "' + pin["commit"] + '"$', f'BASE = "{tip}"')
    test_rel = int(re.search(r"^    pkgrel=(\d+)$", recipe, re.M)[1]) + 1 if release == previous else 1
    recipe = replace_one(recipe, r"^    pkgver=\S+$", f"    pkgver={release}")
    recipe = replace_one(recipe, r"^    pkgrel=\d+$", f"    pkgrel={test_rel}")
    recipe = replace_one(recipe, r"^    _release=\S+$", f"    _release={release}-perpetua-erhai-testing-{test_rel}")
    pin.update(commit=tip)
    recipe = replace_one(recipe, r"^pkgver=\S+$", f"pkgver={release}")
    recipe = replace_one(recipe, r"^pkgrel=\d+$", f"pkgrel={rel}")
    recipe = replace_one(recipe, r"^_release=\S+$", f"_release={release}-perpetua-erhai-{rel}")
    return {path: recipe, charge: review}


def check(root):
    lock = json.loads((root / "sources.lock").read_text())
    pin = lock["perpetua_kernel"]
    tip = commit_sha(github(f"repos/{KERNEL}/commits/{pin['ref']}")["sha"])
    tag = github(f"repos/{UBUNTU}/releases/latest")["tag_name"]
    current = lock["ubuntu_firmware"]["ref"]
    changes = kernel_files(root, pin, tip)
    if version(tag) > version(current):
        changes.update(firmware_files(root, lock, tag))
    if changes:
        changes["sources.lock"] = json.dumps(lock, indent=2) + "\n"
    return changes, f"{tip[:12]}-fw-{lock['ubuntu_firmware']['ref']}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="update local files")
    args = parser.parse_args()
    changes, latest = check(REPO)
    if args.apply:
        for name, content in changes.items():
            (REPO / name).write_text(content)
    print(json.dumps({"latest": latest, "update": bool(changes), "files": sorted(changes)}))


if __name__ == "__main__":
    main()
