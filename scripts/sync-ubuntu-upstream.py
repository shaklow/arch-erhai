#!/usr/bin/env python3
"""Check Perpetua for the daily sync job."""

import argparse
import base64
import json
from pathlib import Path
import re
import subprocess


KERNEL = "denialwm/linux-perpetua"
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
        raise ValueError(f"unsupported kernel version {tag}")
    return tuple(map(int, tag[1:].split(".")))


def commit_sha(value):
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError(f"invalid commit SHA {value}")
    return value


def replace_one(content, pattern, replacement):
    updated, count = re.subn(pattern, lambda _: replacement, content, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"expected exactly one match for {pattern}")
    return updated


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
    changes = kernel_files(root, pin, tip)
    if changes:
        changes["sources.lock"] = json.dumps(lock, indent=2) + "\n"
    return changes, tip[:12]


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
