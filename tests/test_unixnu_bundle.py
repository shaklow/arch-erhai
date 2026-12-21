import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
import tomllib


REPO = Path(__file__).resolve().parents[1]
stage_menu = runpy.run_path(str(REPO / "scripts/stage-unixnu-menu.py"))["stage_menu"]


class UnixnuBundleTests(unittest.TestCase):
    def test_selects_verified_menu_without_changing_other_bundle_roles(self):
        for layout, name in (("android-linux-macos", "unixnu.toml"), ("linux-macos", "unixnu-macos.toml")):
            with self.subTest(layout=layout):
                self.check_menu(layout, name)

    def check_menu(self, layout, name):
        with tempfile.TemporaryDirectory() as work:
            bundle = Path(work)
            manifest_path = bundle / "install.json"
            source = bundle / "unixnu.toml"
            menu = b'version = 1\n[boot]\ndefault = "macos"\n'
            original = {
                "format": 2,
                "layout": layout,
                "version": "0.14.0",
                "files": {
                    "stage0": {"name": "stage0.bin"},
                    "uefi_esp": {"name": "uefi-esp.img"},
                    "esp": {"name": "esp.fat"},
                    "ext4_dxe": {"name": "Ext4Dxe.efi"},
                    "uni_xnu_efi": {"name": "UniXNU.efi"},
                    "unixnu_toml": {
                        "name": source.name,
                        "bytes": len(menu),
                        "sha256": hashlib.sha256(menu).hexdigest(),
                    },
                },
            }
            old = {**original, "version": "0.12.2"}
            manifest_path.write_text(json.dumps(old))
            with self.assertRaisesRegex(ValueError, r"expected a macOS 0\.14\.0 installer bundle"):
                stage_menu(bundle)
            self.assertEqual(json.loads(manifest_path.read_text()), old)
            self.assertFalse((bundle / "unixnu-arch.toml").exists())

            manifest_path.write_text(json.dumps(original))
            source.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "does not match"):
                stage_menu(bundle)
            self.assertEqual(json.loads(manifest_path.read_text()), original)

            source.write_bytes(menu)
            for wrong in ("macos", "linux-macos" if layout.startswith("android-") else "android-linux-macos"):
                with self.assertRaisesRegex(ValueError, "layout"):
                    stage_menu(bundle, wrong)
                self.assertEqual(json.loads(manifest_path.read_text()), original)
                self.assertFalse((bundle / "unixnu-arch.toml").exists())
            stage_menu(bundle, layout)
            new_data = manifest_path.read_bytes()
            new_manifest = json.loads(new_data)
            role = new_manifest["files"].pop("unixnu_toml")
            original["files"].pop("unixnu_toml")
            self.assertEqual(new_manifest, original)
            selected = (bundle / role["name"]).read_bytes()
            self.assertEqual(selected, (REPO / "boot/unixnu" / name).read_bytes())
            if layout == "linux-macos":
                config = tomllib.loads(selected.decode())
                triple = tomllib.loads((REPO / "boot/unixnu/unixnu.toml").read_text())
                triple["entry"] = [e for e in triple["entry"] if e["id"] != "android"]
                self.assertEqual(config, triple)
                self.assertEqual(config["boot"]["default"], "macos")
            self.assertEqual((len(selected), hashlib.sha256(selected).hexdigest()), (role["bytes"], role["sha256"]))
            self.assertEqual(source.read_bytes(), menu)
            stage_menu(bundle)
            self.assertEqual(manifest_path.read_bytes(), new_data)

    def test_update_only_bundle_keeps_installed_menu(self):
        with tempfile.TemporaryDirectory() as work:
            bundle = Path(work)
            manifest = bundle / "install.json"
            original = json.dumps({"format": "update-1", "layout": "android-linux-macos",
                                   "version": "0.14.0", "files": {}})
            manifest.write_text(original)
            with self.assertRaisesRegex(ValueError, "format-2"):
                stage_menu(bundle)
            self.assertEqual(manifest.read_text(), original)
            self.assertEqual(list(bundle.iterdir()), [manifest])
