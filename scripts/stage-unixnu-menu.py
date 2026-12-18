#!/usr/bin/env python3
"""Select the Arch menu in a private UniXNU installer bundle."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile


MENU = Path(__file__).resolve().parents[1] / "boot/unixnu/unixnu.toml"
MENUS = {"android-linux-macos": MENU, "linux-macos": MENU.with_name("unixnu-macos.toml")}
BUNDLE_VERSION = json.loads((MENU.parents[2] / "sources.lock").read_text())["unixnu"]["ref"].removeprefix("v")


def stage_menu(bundle, expected_layout=None):
    manifest_path = bundle / "install.json"
    manifest = json.loads(manifest_path.read_text())
    layout = manifest.get("layout")
    if manifest.get("format") != 2 or layout not in MENUS:
        raise ValueError("expected a format-2 linux-macos or android-linux-macos installer bundle")
    if expected_layout is not None and layout != expected_layout:
        raise ValueError("bundle does not match the requested layout")
    if manifest.get("version") != BUNDLE_VERSION:
        raise ValueError(f"expected a macOS {BUNDLE_VERSION} installer bundle")
    files = manifest["files"]
    if not {"esp", "stage0", "uefi_esp", "uni_xnu_efi", "ext4_dxe", "unixnu_toml"} <= files.keys():
        raise ValueError("bundle has an incomplete UniXNU installation")
    original = files["unixnu_toml"]
    if original["name"] not in ("unixnu.toml", "unixnu-arch.toml"):
        raise ValueError("unexpected upstream menu filename")
    data = (bundle / original["name"]).read_bytes()
    if len(data) != original["bytes"] or hashlib.sha256(data).hexdigest() != original["sha256"]:
        raise ValueError("the menu does not match the current bundle manifest")

    menu = MENUS[layout].read_bytes()
    name = "unixnu-arch.toml"
    if original["name"] == name and data == menu:
        return
    target = bundle / name
    if not target.exists():
        with target.open("xb") as output:
            output.write(menu)
            output.flush()
            os.fsync(output.fileno())
    elif target.is_symlink() or target.read_bytes() != menu:
        raise ValueError(f"{target} already exists with different contents")

    files["unixnu_toml"] = {"name": name, "bytes": len(menu), "sha256": hashlib.sha256(menu).hexdigest()}
    with tempfile.NamedTemporaryFile(mode="w", dir=bundle, prefix=".install-", delete=False) as output:
        pending = Path(output.name)
        try:
            json.dump(manifest, output, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
            os.replace(pending, manifest_path)
        finally:
            pending.unlink(missing_ok=True)
    fd = os.open(bundle, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--layout", choices=MENUS, help="require this bundle layout")
    args = parser.parse_args()
    try:
        stage_menu(args.bundle, args.layout)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"stage-unixnu-menu: {error}\n")


if __name__ == "__main__":
    main()
