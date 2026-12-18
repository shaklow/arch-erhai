# SPDX-License-Identifier: GPL-2.0-only
import gzip
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
import uuid

import preflight as p


class ByteAudit(TestCase):
    def boot(self, *, changed_shell=False, wrong_branch=False, old_selector=False):
        shell, fd = b"s" * 128, b"f" * 512
        policy = dict(shellcode_bytes=len(shell), shellcode_sha256=p.a.sha(shell),
                      mu_fd_bytes=len(fd), mu_fd_base=0xa7100000)
        body = bytearray(4096)
        struct.pack_into("<IIQQQ", body, 0, 0x14000010 if not old_selector else 0x14000011,
                         0x14000100 if not wrong_branch else 0x14010000, 0, 6144, 8)
        struct.pack_into("<QQQ", body, 32, policy["mu_fd_base"], len(fd), len(body))
        body[56:60] = b"ARMd"
        body[64:192] = shell if not changed_shell else bytes(128)
        body += fd
        k = gzip.compress(body, mtime=0)
        head = bytearray(4096)
        head[:8] = b"ANDROID!"
        struct.pack_into("<IIII16xI", head, 8, len(k), 0, 0, 1584, 4)
        boot = bytes(head) + k + bytes(-len(k) % p.PAGE)
        return boot, p.a.sha(fd), policy

    def read(self, **kw):
        boot, sha, rules = self.boot(**kw)
        return p.mu_inventory(boot, lambda d: None, sha, rules)

    def test_exact_legacy_bytes(self):
        self.assertEqual(self.read(), {"kernel_bytes": 4608, "image_size": 6144,
                                      "ramdisk_bytes": 0, "avb_digest": False})

    def test_changed_android_dispatcher(self):
        with self.assertRaisesRegex(ValueError, "original Android dispatcher"):
            self.read(changed_shell=True)

    def test_wrong_android_branch(self):
        with self.assertRaisesRegex(ValueError, "original Android entry"):
            self.read(wrong_branch=True)

    def test_never_compose_historical_selector(self):
        with self.assertRaisesRegex(ValueError, "old selector not accepted"):
            self.read(old_selector=True)

    def test_wrong_fd_and_padding(self):
        b, sha, rules = self.boot()
        with self.assertRaisesRegex(ValueError, "original Mu FD"):
            p.mu_inventory(b, lambda d: None, "0" * 64, rules)
        with self.assertRaisesRegex(ValueError, "trailing bytes"):
            p.mu_inventory(b + b"x", lambda d: None, sha, rules)

    def test_placement_does_not_cross_abl_limit(self):
        board = {"boot": {"stage0": {"kernel_load": 0xA8000000, "initrd_top": 0xB7FFF000,
                                     "dtb_window": 0x201000}}}
        mu = self.read()
        self.assertEqual(p.placements(mu, 123456, board)["shim_offset"], 2 << 20)
        with self.assertRaisesRegex(ValueError, "ABL window"):
            p.placements(mu, 256 * p.MIB, board)
        with self.assertRaisesRegex(ValueError, "ABL window"):
            p.placements(dict(mu, image_size=1 << 27), 1024, board)

    def test_old_and_update_bundles_not_mislabeled(self):
        with TemporaryDirectory() as folder:
            d = Path(folder)
            for fmt, version in ((2, "v0.11.1"), ("update-1", "v0.12.2"), (2, "v9.0.0")):
                (d / "install.json").write_text(json.dumps(dict(format=fmt, version=version, layout="macos")))
                with self.assertRaisesRegex(ValueError, "full v0.12.2"):
                    p.store_bundle(d, d / "mem", d, {})

    def test_no_enabled_hardware_bindings(self):
        self.assertEqual(p.HARDWARE_BINDINGS, ())
        self.assertEqual(p.CAPABILITY, "NO_REVIEWED_CURRENT_MU_PROVIDER_OR_COLD_ROUTER")


@skipUnless(os.getenv("ERHAI_MAC_TEST_UPSTREAM"), "test exact source with ERHAI_MAC_TEST_UPSTREAM")
class GPTAudit(TestCase):
    def setUp(self):
        self.dir = TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "gpt.json"
        self.board = p.source(Path(os.environ["ERHAI_MAC_TEST_UPSTREAM"]).resolve())
        self.parts = []

        def part(name, type_, start, span):
            self.parts.append(dict(name=name, type=type_, start=start, size=span,
                                   uuid=str(uuid.uuid5(uuid.NAMESPACE_DNS, name))))
        for r in self.board["installer"]["protected"]:
            part(r["name"], r["type"], r["first"], r["last"] - r["first"] + 1)
        start = self.board["installer"]["userdata_first_lba"]
        add = 80 * p.GIB // p.PAGE
        part("userdata", "1b81e7e6-f50d-419b-a739-2aeef8da3335", start, add)
        start += add
        for name, size in (("esp", p.a.IMAGE_BYTES), ("linux", 60 * p.GIB)):
            part(name, sorted(p.A_ROLES[name][0])[0], start, size // p.PAGE)
            start += size // p.PAGE
        for n, (guid, size) in p.MAC_ROLES.items():
            count = (size or 70 * p.GIB) // p.PAGE
            part(n, guid, start, count)
            start += count

    def table(self):
        self.path.write_text(json.dumps({"partitiontable": dict(label="gpt", unit="sectors",
                                                               sectorsize=4096, partitions=self.parts)}))
        return p.geometry([self.path], self.board)

    def test_separate_macos_volumes_do_not_authorize(self):
        t = self.table()
        self.assertNotEqual(t["esp"]["guid"], t["macos_esp"]["guid"])
        self.assertEqual(t["macos_nvram"]["size"], 8 * p.MIB)
        self.assertFalse(p.HARDWARE_BINDINGS)

    def test_old_macos_partition(self):
        self.parts[-1]["name"] = "macos_root"
        with self.assertRaisesRegex(ValueError, "legacy"):
            self.table()

    def test_overlapping_extents(self):
        self.parts[-1]["start"] = self.parts[-2]["start"]
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.table()

    def test_one_esp_cannot_be_both(self):
        self.parts[-3]["uuid"] = self.parts[-5]["uuid"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.table()

    def test_snapshot_pins_and_identity(self):
        t = self.table()
        record = dict(status="EXPERIMENT-NOT-DEVICE-VERIFIED", files=dict(p.a.ASSET_HASHES),
                      layout=dict(esp_partuuid=t["esp"]["guid"], root_partuuid=t["linux"]["guid"]))
        p.route_inventory(record, t)
        record["files"]["EFI/Microsoft/Boot/bootmgfw.efi"] = "x"
        with self.assertRaisesRegex(ValueError, "unexpected Route A payload"):
            p.route_inventory(record, t)
