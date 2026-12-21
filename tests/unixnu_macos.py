"""Run our menu through the pinned installer's simulated fastboot and ESP."""
import json
from pathlib import Path
import runpy
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "tests/installer"))
import test_install as upstream

stage_menu = runpy.run_path(str(ROOT / "scripts/stage-unixnu-menu.py"))["stage_menu"]


class ArchInstall(upstream.Acceptance):
    def test_update_preserves_arch(self):
        original = runpy.run_path(str(Path(sys.argv[2]) / "tools/installer/layout.py"))
        for layout, menu in (("linux-macos", "unixnu-macos.toml"),
                             ("android-linux-macos", "unixnu.toml")):
            for split in (False, True):
                with self.subTest(layout=layout, split=split):
                    table = upstream.installed_table(layout)
                    if split:
                        prev = original["plan"](upstream.original_table(), layout, 0)
                        table = upstream.replace(table, parts=[
                            upstream.Partition(p.number, p.first, p.last, p.name, p.kind, p.guid or upstream.GUID)
                            for p in prev.parts])
                    app = self.app(action="update", apply=True, layout=layout, table=table)
                    app.args.work = app.work = self.root / f"update-{layout}-{split}"
                    path = "/run/esp/" + upstream.main.MENU
                    saved = (ROOT / "boot/unixnu" / menu).read_bytes()
                    app.channel.files[path] = saved
                    self.run_app(app)
                    self.assertEqual(app.channel.files[path], saved)
                    self.assertEqual(app.channel.table.parts, table.parts)
                    self.assertFalse(any("erase" in c or "flash" in c for c in app.fb.commands))


    def test_keep_arch_on_macos_reinstall(self):
        for layout, menu, boot in (
            ("linux-macos", "unixnu-macos.toml", self.hooked_macos_boot),
            ("android-linux-macos", "unixnu.toml", self.hooked_android_boot),
        ):
            with self.subTest(layout=layout):
                table = upstream.distinct(upstream.installed_table(layout))
                app = self.keep_app(layout, table, boot, layout=layout)
                path = "/run/esp/" + upstream.main.MENU
                saved = (ROOT / "boot/unixnu" / menu).read_bytes()
                app.channel.files[path] = saved
                self.run_app(app)
                self.assertEqual(app.channel.files[path], saved)
                self.assertEqual(app.channel.table.parts, table.parts)
                for command in app.fb.commands:
                    self.assertNotIn("erase", command)
                    if "flash" in command:
                        self.assertIn(command[-2], ("boot_a", "macos_esp", "macos_nvram", upstream.MACOS_NAME))

    def test_arch_menu(self):
        for layout, menu, android in (
            ("linux-macos", "unixnu-macos.toml", False),
            ("android-linux-macos", "unixnu.toml", True),
        ):
            with self.subTest(layout=layout):
                bundle, manifest = self.make_bundle(layout)
                # The fixture names files after their role. Match tools/installer-pack.
                manifest["version"] = (upstream.REPO / "VERSION").read_text().strip()
                (bundle / "unixnu_toml").rename(bundle / "unixnu.toml")
                manifest["files"]["unixnu_toml"]["name"] = "unixnu.toml"
                (bundle / "install.json").write_text(json.dumps(manifest))
                stage_menu(bundle, layout)
                app = self.app(layout=layout, bundle=bundle, apply=True)
                self.run_app(app)
                self.assertEqual(app.channel.files["/run/esp/" + upstream.main.MENU],
                                 (ROOT / "boot/unixnu" / menu).read_bytes())
                self.assertIn("flash-boot:boot_a", app.state["completed"])
                boot = (app.work / "boot-target.img").read_bytes()
                self.assertEqual(upstream.HOOK["inspect_hooked_boot"](boot)["have_android"], android)


if __name__ == "__main__":
    # Run only our integration case. CI runs all upstream tests separately.
    cases = ["test_arch_menu", "test_keep_arch_on_macos_reinstall"]
    if len(sys.argv) > 2:
        cases.append("test_update_preserves_arch")
    suite = unittest.TestSuite(ArchInstall(name) for name in cases)
    sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
