#!/usr/bin/env python3
"""Propose the kernel and firmware pair from a newer Ubuntu Erhai release."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess


UBUNTU = "yzddmr6/onepluspad-2pro-mainline"
KERNEL = "yzddmr6/linux-sm8750"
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


def proposed_files(root, lock, tag):
    commit = commit_sha(github(f"repos/{UBUNTU}/commits/{tag}")["sha"])
    kernel = json.loads(file_at(UBUNTU, "kernel/source.json", commit))["kernel"]
    new_sha = commit_sha(kernel["commit"])
    board = "arch/arm64/boot/dts/qcom/sm8750-erhai.dts"
    if (kernel["repository"].removesuffix(".git") != f"https://github.com/{KERNEL}"
            or kernel["board_dts"] != board):
        raise ValueError("review the changed kernel source or board device tree before adopting it")
    baseline = kernel["baseline_tag"]
    if not re.fullmatch(r"v[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-rc[0-9]+)?", baseline):
        raise ValueError(f"unsupported Linux baseline {baseline}")

    manifest = file_at(UBUNTU, "packaging/firmware-manifest.json", commit)
    firmware = json.loads(manifest)["files"]
    paths = {entry["install"] for entry in firmware}
    if not {"qca/gngbtfw20.mbn", "qca/gngbtnv20.bin"} <= paths or len(paths) != len(firmware):
        raise ValueError("review the changed firmware layout before adopting it")
    if any(not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) for entry in firmware):
        raise ValueError("invalid firmware hashes")

    prefix = lock["ubuntu_kernel"]["base_version"]
    if baseline != "v" + prefix.replace(".0-rc", "-rc") and baseline != "v" + prefix:
        lock["ubuntu_kernel"]["base"] = commit_sha(github(f"repos/{KERNEL}/commits/{baseline}")["sha"])
    makefile = file_at(KERNEL, "Makefile", new_sha).decode()
    values = dict(re.findall(r"^(VERSION|PATCHLEVEL|SUBLEVEL|EXTRAVERSION)\s*=[ \t]*(.*)$", makefile, re.M))
    linux_release = f"{values['VERSION']}.{values['PATCHLEVEL']}.{values['SUBLEVEL']}{values['EXTRAVERSION']}"
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-rc[0-9]+)?", linux_release):
        raise ValueError(f"unsupported kernel release {linux_release}")
    config = file_at(KERNEL, "arch/arm64/configs/erhai-firstboot.config", new_sha).decode()
    match = re.search(r'^CONFIG_LOCALVERSION="([-A-Za-z0-9.]*)"$', config, re.M)
    if not match:
        raise ValueError("review the changed Erhai local version configuration")
    localversion = f"-arch-erhai-u{tag[1:]}"
    release = f"{linux_release}{match[1]}{localversion}"
    if len(release) > 63:
        raise ValueError(f"kernel release is too long: {release}")

    lock["ubuntu_kernel"].update(ref=kernel["branch"], commit=new_sha, base_version=linux_release)
    lock["ubuntu_firmware"].update(ref=tag, commit=commit, manifest_sha256=checksum(manifest))

    kernel_script = "scripts/build-kernel.sh"
    kernel_recipe = "packages/linux-erhai/PKGBUILD"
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
    linux_recipe = replace_one(read(kernel_recipe), r"^pkgver=\S+$", f"pkgver={linux_release.replace('-', '')}")
    linux_recipe = replace_one(linux_recipe, r"^pkgrel=[0-9]+$", "pkgrel=1")
    linux_recipe = replace_one(linux_recipe, r"^_release=\S+$", f"_release={release}")
    linux_recipe = replace_one(linux_recipe, r"Shared Ubuntu Erhai v[0-9.]+ kernel", f"Shared Ubuntu Erhai {tag} kernel")
    return {
        "sources.lock": json.dumps(lock, indent=2) + "\n",
        kernel_script: replace_one(read(kernel_script), r"LOCALVERSION=-arch-erhai-[A-Za-z0-9.]+", f"LOCALVERSION={localversion}"),
        kernel_recipe: linux_recipe,
        firmware_stager: stager,
        firmware_recipe: recipe,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="update local files for a newer release")
    args = parser.parse_args()
    lock = json.loads((REPO / "sources.lock").read_text())
    current = lock["ubuntu_firmware"]["ref"]
    official = github(f"repos/{UBUNTU}/releases/latest")
    tag = official["tag_name"]
    changed = version(tag) > version(current)
    if changed:
        changes = proposed_files(REPO, lock, tag)
        if args.apply:
            for name, content in changes.items():
                (REPO / name).write_text(content)
    print(json.dumps({"current": current, "latest": tag, "update": changed}))


if __name__ == "__main__":
    main()
