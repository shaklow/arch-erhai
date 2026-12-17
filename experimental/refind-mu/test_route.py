# SPDX-License-Identifier: GPL-2.0-only
"""Offline regression tests for exact paths, root/ESP safety and verification."""
import importlib.util
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from zipfile import ZipFile

import assets as a

spec = importlib.util.spec_from_file_location("route", Path(__file__).with_name("route-a.py"))
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)

ROOT = "11111111-1111-4111-8111-111111111111"
ESP = "22222222-2222-4222-8222-222222222222"


class StageTests(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.observation = self.root / "probe"
        self.gpt = self.root / "gpt"
        self.observation.write_text(json.dumps(
            {"model": "OPD2413", "device": "erhai", "platform": "sun", "android_build": "fixture"}))
        self.parts = [
            {"type": "0fc63daf-8483-4772-8e79-3d69d8477de4", "uuid": ROOT,
             "name": "linux", "node": "root-sample", "start": 2048, "size": 16777216},
            {"type": "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "uuid": ESP,
             "name": "esp", "node": "esp-sample", "start": 16779264, "size": 76800},
        ]
        self.table = {"label": "gpt", "unit": "sectors", "sectorsize": 4096, "partitions": self.parts}

    def plan(self, paths=None):
        self.gpt.write_text(json.dumps({"partitiontable": self.table}))
        return route.layout(self.observation, paths or [self.gpt], route.guid(ROOT), route.guid(ESP))

    def test_plan(self):
        result = self.plan()
        self.assertEqual(result["planned"]["esp"]["size_bytes"], a.IMAGE_BYTES)
        self.assertEqual(route.command_line(result), f"root=PARTUUID={ROOT} rootwait rw rootfstype=ext4 mem_sleep_default=s2idle")

    def test_wrong_device(self):
        self.observation.write_text('{"model":"OPD2408","device":"erhai","platform":"sun","android_build":"fixture"}')
        with self.assertRaisesRegex(ValueError, "OPD2413"):
            self.plan()

    def test_unknown_lun_geometry(self):
        self.table["sectorsize"] = 512
        with self.assertRaisesRegex(ValueError, "4096"):
            self.plan()

    def test_inadequate_capacity(self):
        self.parts[1]["size"] = 32768
        with self.assertRaisesRegex(ValueError, "300 MiB"):
            self.plan()

    def test_wrong_esp_type(self):
        self.parts[1]["type"] = self.parts[0]["type"]
        with self.assertRaisesRegex(ValueError, "GPT type"):
            self.plan()

    def test_duplicate_uuid(self):
        self.parts.append(self.parts[1].copy())
        with self.assertRaisesRegex(ValueError, "more than once"):
            self.plan()

    def test_unixnu_layout_not_migrated(self):
        self.parts[1]["name"] = "macos_esp"
        with self.assertRaisesRegex(ValueError, "GPT labels"):
            self.plan()

    def test_legacy_or_live_root_not_modified(self):
        with self.assertRaisesRegex(ValueError, "offline"):
            route.accept_root(Path("/"))
        route.accept_root(self.root)
        fn = self.root / "usr/share/libalpm/hooks/95-erhai-install-uki.hook"
        fn.parent.mkdir(parents=True)
        fn.write_text("")
        with self.assertRaisesRegex(ValueError, "boot-management"):
            route.accept_root(self.root)

    def test_disallowed_symlinks(self):
        path = self.root / "link"
        path.symlink_to(a.__file__)
        with self.assertRaisesRegex(ValueError, "linked"):
            route.inside(self.root, "link")
        with self.assertRaisesRegex(ValueError, "symlinks"):
            route.file_manifest(self.root)

    def test_only_dedicated_outputs(self):
        for out in (a.REPO / "new", self.root):
            with self.assertRaisesRegex(ValueError, "new output"):
                route.build(out, None, None, None, None, None)

    def test_publish_does_not_overwrite_empty_destination(self):
        src, dst = self.root / "src", self.root / "dst"
        src.mkdir()
        dst.mkdir()
        with self.assertRaises(FileExistsError):
            a.publish_new(src, dst)
        self.assertTrue(src.is_dir() and dst.is_dir())
        a.publish_new(src, self.root / "new")
        self.assertFalse(src.exists())

    def test_fixed_menu(self):
        rows = route.chosen_rows({"release": "7.3.7-stable"}, None)
        menu = route.menu(rows)
        self.assertEqual(menu.count('menuentry '), 2)
        for s in (r'\EFI\ArchErhai\linux-erhai-7.3.7-stable.efi',
                  r'\EFI\android\AndroidBootPkg.efi', 'default_selection "Arch stable"',
                  'scanfor manual', 'use_nvram false', 'timeout 0', r'icons\os_arch.png'):
            self.assertIn(s, menu)
        for s in ("macos", "windows", "initrd ", "options ", "firmware_bootnum ", "arch testing"):
            self.assertNotIn(s, menu.casefold())
        rows = route.chosen_rows(rows[route.STABLE], {"release": "7.3.7-testing"})
        self.assertIn(r'\EFI\ArchErhai\linux-erhai-testing-7.3.7-testing.efi', route.menu(rows))
        self.assertEqual(route.menu(rows).count('menuentry '), 3)
        self.assertIn(r'icons\os_linux.png', route.menu(rows))
        with self.assertRaisesRegex(ValueError, "same kernel"):
            route.chosen_rows(rows[route.STABLE], rows[route.STABLE])

    def test_untrusted_release_and_relative_path(self):
        for value in ("../test", r"7\test", "7/test", "7" * 64):
            with self.assertRaises(ValueError):
                route.uki_path(route.STABLE, {"release": value})
        for p in ("kernel/../elsewhere.ko", "/kernel/x", "kernel//x", "usr/file"):
            with self.assertRaises(ValueError):
                route.safe_module(p)

    def test_esp_type_and_sector_size(self):
        img = self.root / "fat"
        header = bytearray(512)
        header[510:512] = b"\x55\xaa"
        struct.pack_into("<HBHBHH", header, 11, 4096, 1, 32, 2, 0, 0)
        struct.pack_into("<II", header, 32, 76800, 76)
        with img.open("wb") as f:
            f.write(header)
            f.truncate(a.IMAGE_BYTES)
        self.assertGreater(a.fat_geometry(img)["clusters"], 65525)
        header[13] = 2
        with img.open("r+b") as f:
            f.write(header)
        with self.assertRaisesRegex(ValueError, "geometry"):
            a.fat_geometry(img)

    def test_lock_guard(self):
        self.observation.write_bytes(b"not the installer")
        with self.assertRaisesRegex(ValueError, "installer.*SHA-256"):
            a.acquire(self.observation, self.observation, self.root)

    def test_zip_members_exact_and_bounded(self):
        z = self.root / "asset.zip"
        with ZipFile(z, "w") as f:
            f.writestr("other", b"x")
        with ZipFile(z) as f:
            self.assertEqual(a.zip_member(f, "other", 1), b"x")
            with self.assertRaises(ValueError):
                a.zip_member(f, "other", 0)
            with self.assertRaises(ValueError):
                a.zip_member(f, "missing", 1)

    def test_uki_sections_cannot_replace_payload(self):
        efi = self.root / "efi"
        row = {"release": "7.3.7"}
        meta = {".uname": {"text": "7.3.7"}, ".cmdline": {"text": "fixed"}}
        for part in (".linux", ".dtb", ".initrd"):
            p = self.root / part[1:]
            p.write_text(part)
            row[part] = p
            meta[part] = {"sha256": a.digest(p)}
        with mock.patch.object(a, "app"), mock.patch.object(a, "read") as read:
            read.return_value = json.dumps(meta).encode()
            route.inspect(efi, row, "fixed")
            for section in (*meta.keys(), ".dtbauto", ".profile"):
                read.return_value = json.dumps({**meta, section: {"text": "bad", "sha256": "bad"}}).encode()
                with self.assertRaises(ValueError):
                    route.inspect(efi, row, "fixed")
