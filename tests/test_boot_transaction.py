import errno
import hashlib
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import tempfile
import tomllib
import unittest
from unittest.mock import patch


BOOT_TOOL = Path(__file__).resolve().parents[1] / "packages/erhai-boot/erhai-boot"
spec = spec_from_loader("erhai_boot", SourceFileLoader("erhai_boot", str(BOOT_TOOL)))
boot_tool = module_from_spec(spec)
spec.loader.exec_module(boot_tool)


class BootTransactionTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.boot = self.root / "boot"
        self.boot.mkdir()
        cmdline = self.root / boot_tool.CONFIG
        cmdline.parent.mkdir(parents=True)
        cmdline.write_text("root=PARTUUID=01234567-89ab-cdef-0123-456789abcdef rootfstype=ext4\n")
        self.old, self.new = "7.2.15-erhai-old", "7.2.15-erhai-new"
        for release in (self.old, self.new):
            kernel = self.root / boot_tool.KERNELS / release
            kernel.mkdir(parents=True)
            (kernel / "kernelrelease").write_text(release)
            (kernel / "Image").write_bytes(b"kernel")
            (kernel / "sm8750-erhai.dtb").write_bytes(b"device tree")
            modules = self.root / "usr/lib/modules" / release
            (modules / "kernel").mkdir(parents=True)
            (modules / "modules.dep").write_text("kernel/example.ko:\n")
            (modules / "modules.dep.bin").write_bytes(b"module index")
            (modules / "kernel/example.ko").write_bytes(b"module")
            checksum = hashlib.sha256(b"module").hexdigest()
            (kernel / "modules.sha256").write_text(f"{checksum}  kernel/example.ko\n")
        self.fallback = self.boot / boot_tool.image_name(self.old)
        self.fallback.write_bytes(b"existing UKI")
        self.incoming = self.root / "new.efi"
        self.incoming.write_bytes(b"new UKI")
        self.destination = self.boot / boot_tool.image_name(self.new)

    def test_publish_rollback_and_restore_can_be_retried(self):
        with patch.object(boot_tool, "verify_uki"):
            for _ in range(2):
                boot_tool.publish(self.root, self.boot, self.new, self.incoming)
            self.assertEqual(self.destination.read_bytes(), self.incoming.read_bytes())
            for _ in range(2):
                boot_tool.rollback(self.root, self.boot, self.new, self.old)
            self.assertFalse(self.destination.exists())
            self.assertTrue(self.destination.with_suffix(".disabled").exists())
            for _ in range(2):
                boot_tool.restore(self.root, self.boot, self.new)
        self.assertEqual(self.destination.read_bytes(), self.incoming.read_bytes())
        self.assertEqual(self.fallback.read_bytes(), b"existing UKI")

    def test_no_space_leaves_the_fallback_intact(self):
        with patch.object(boot_tool.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
            with self.assertRaisesRegex(ValueError, "insufficient space"):
                boot_tool.publish(self.root, self.boot, self.new, self.incoming)
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.fallback.read_bytes(), b"existing UKI")

    def test_failed_commit_does_not_leave_a_discoverable_uki(self):
        with patch.object(boot_tool, "verify_uki"), patch.object(
            boot_tool.os, "link", side_effect=OSError(errno.ENOSPC, "no space left")
        ):
            with self.assertRaises(OSError):
                boot_tool.publish(self.root, self.boot, self.new, self.incoming)
        self.assertEqual(list(self.boot.iterdir()), [self.fallback])

    def test_invalid_input_leaves_the_fallback_intact(self):
        with self.assertRaisesRegex(ValueError, "missing PE"):
            boot_tool.publish(self.root, self.boot, self.new, self.incoming)
        self.assertEqual(list(self.boot.iterdir()), [self.fallback])

    def test_incomplete_modules_cannot_be_used_for_update_or_fallback(self):
        (self.root / "usr/lib/modules" / self.old / "kernel/example.ko").unlink()
        self.destination.write_bytes(b"new UKI")
        with self.assertRaisesRegex(ValueError, "missing .* module"):
            boot_tool.rollback(self.root, self.boot, self.new, self.old)
        self.assertTrue(self.destination.is_file())

    def test_damaged_module_prevents_publishing(self):
        (self.root / "usr/lib/modules" / self.new / "kernel/example.ko").write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            boot_tool.publish(self.root, self.boot, self.new, self.incoming)
        self.assertFalse(self.destination.exists())

    def test_live_boot_must_be_on_the_configured_root_partition(self):
        mounted = {"target": "/boot", "fstype": "ext4", "partuuid": "01234567-89ab-cdef-0123-456789abcdef"}
        with patch.object(boot_tool, "read_cmdline", return_value=("", mounted["partuuid"], "ext4")):
            with patch.object(boot_tool, "mount_at", return_value=mounted):
                with self.assertRaisesRegex(ValueError, "configured Erhai root filesystem"):
                    boot_tool.verify_live_mount(Path("/"), Path("/boot"))

    def test_pacman_hook_rejects_unexpected_paths(self):
        self.assertEqual(list(boot_tool.targets([f"{boot_tool.KERNELS}/{self.new}/Image\n"])), [self.new])
        with self.assertRaises(ValueError):
            list(boot_tool.targets(["usr/lib/modules/unrelated\n"]))

    def prepare_split(self):
        (self.root / boot_tool.CONFIG).unlink()
        boot_tool.configure_unixnu(self.root, self.boot, "01234567-89ab-cdef-0123-456789abcdef")
        for release in (self.old, self.new):
            image = bytearray(80)
            image[:2] = b"MZ"
            struct.pack_into("<I", image, 0x3c, 64)
            image[64:70] = b"PE\0\0\x64\xaa"
            target = self.root / boot_tool.KERNELS / release
            (target / "Image").write_bytes(image + release.encode())
            (target / "sm8750-erhai.dtb").write_bytes(struct.pack(">II", 0xd00dfeed, 40) + bytes(32))

    def prepare_series(self):
        self.prepare_split()
        self.markers = self.root / "usr/lib/erhai/series"
        self.markers.mkdir()
        (self.markers / "linux-erhai").write_text(self.old)
        self.images = {self.old: self.incoming, self.new: self.incoming}
        listing = "init\n" + "".join(f"usr/lib/modules/{release}/\n" for release in self.images)
        mock = patch.object(boot_tool.subprocess, "check_output", return_value=listing)
        mock.start()
        self.addCleanup(mock.stop)
        boot_tool.rebuild_series(self.root, self.boot, supplied=self.images)

    def test_series_upgrade_removes_old_and_hardlinks_aliases(self):
        self.prepare_series()
        first = boot_tool.split_state(self.boot)
        (self.markers / "linux-erhai").write_text(self.new)
        (self.root / boot_tool.KERNELS / self.old / "Image").unlink()
        boot_tool.rebuild_series(self.root, self.boot, supplied=self.images)
        self.assertFalse(first.exists())
        state = boot_tool.split_state(self.boot)
        for alias in ("current", "fallback"):
            self.assertTrue((state / alias / "vmlinuz").samefile(state / "linux-erhai/vmlinuz"))
        self.assertNotIn(self.old, (state / "kernels.toml").read_text())
        with self.assertRaisesRegex(ValueError, "last kernel"):
            boot_tool.guard_series(self.root, self.boot, {"linux-erhai"})

    def test_promote_default_while_migrating_from_testing_to_lts(self):
        self.prepare_series()
        testing = self.markers / "linux-erhai-testing"
        testing.write_text(self.new)
        boot_tool.rebuild_series(self.root, self.boot, testing.name, supplied=self.images)
        # Updating linux-erhai must not silently change a user's selected series.
        boot_tool.rebuild_series(self.root, self.boot, supplied=self.images)
        with self.assertRaisesRegex(ValueError, "different default"):
            boot_tool.guard_series(self.root, self.boot, {testing.name})
        boot_tool.rebuild_series(self.root, self.boot, "linux-erhai")
        boot_tool.guard_series(self.root, self.boot, {testing.name})
        testing.unlink()
        (self.markers / "linux-erhai-lts").write_text(self.new)
        boot_tool.rebuild_series(self.root, self.boot, supplied=self.images)
        state = boot_tool.split_state(self.boot)
        self.assertFalse((state / testing.name).exists())
        self.assertEqual(boot_tool.slot_release(state / "current"), self.old)
        self.assertEqual(boot_tool.slot_release(state / "fallback"), self.new)
        boot_tool.rebuild_series(self.root, self.boot, "linux-erhai-lts")
        state = boot_tool.split_state(self.boot)
        self.assertEqual(boot_tool.slot_release(state / "current"), self.new)
        self.assertEqual(boot_tool.slot_release(state / "fallback"), self.old)

    def test_series_default_repair_and_uninstall(self):
        self.prepare_series()
        test = "linux-erhai-testing"
        (self.markers / test).write_text(self.new)
        boot_tool.rebuild_series(self.root, self.boot, supplied=self.images)
        state = boot_tool.split_state(self.boot)
        self.assertEqual(boot_tool.slot_release(state / "current"), self.old)
        with self.assertRaisesRegex(ValueError, "different default"):
            boot_tool.guard_series(self.root, self.boot, {"linux-erhai"})
        boot_tool.rebuild_series(self.root, self.boot, test)
        state = boot_tool.split_state(self.boot)
        self.assertEqual(boot_tool.slot_release(state / "current"), self.new)
        (state / "kernels.toml").write_text("bad")
        with self.assertRaisesRegex(ValueError, "stale"):
            boot_tool.show_series(self.root, self.boot, True)
        boot_tool.rebuild_series(self.root, self.boot, supplied=self.images)
        boot_tool.guard_series(self.root, self.boot, {"linux-erhai"})
        (self.markers / "linux-erhai").unlink()
        boot_tool.rebuild_series(self.root, self.boot)
        state = boot_tool.split_state(self.boot)
        self.assertFalse((state / "linux-erhai").exists())
        index = tomllib.loads((state / "kernels.toml").read_text())
        self.assertEqual(index["default"], test)
        self.assertEqual(index["kernels"], {test: self.new})
        boot_tool.show_series(self.root, self.boot, True)

    def test_series_does_not_activate_failed_update(self):
        self.prepare_series()
        before = boot_tool.split_state(self.boot)
        (self.markers / "linux-erhai-lts").write_text(self.new)
        with patch.object(boot_tool, "checkpoint", side_effect=OSError("checkpoint failed")):
            with self.assertRaises(OSError):
                boot_tool.rebuild_series(self.root, self.boot, supplied=self.images)
        self.assertEqual(before, boot_tool.split_state(self.boot))
        (self.markers / "linux-erhai-lts").write_text(self.old)
        with self.assertRaisesRegex(ValueError, "share"):
            boot_tool.rebuild_series(self.root, self.boot, supplied=self.images)

    def split_install(self, release):
        with patch.object(boot_tool.subprocess, "check_output",
                          return_value=f"init\nusr/lib/modules/{release}/\n"):
            boot_tool.publish_split(self.root, self.boot, release, self.incoming)

    def test_unixnu_upgrade_and_rollback_match_the_menu(self):
        self.prepare_split()
        boot_tool.configure_unixnu(self.root, self.boot, "01234567-89ab-cdef-0123-456789abcdef")
        self.split_install(self.old)
        self.split_install(self.new)
        self.split_install(self.new)
        config = tomllib.loads((BOOT_TOOL.parents[2] / "boot/unixnu/unixnu.toml").read_text())
        entries = {entry["id"]: entry for entry in config["entry"]}
        for name, release in (("current", self.new), ("fallback", self.old)):
            entry = entries["linux" if name == "current" else "linux-fallback"]
            self.assertEqual(entry["type"], "linux")
            for key, filename in zip(("path", "initrd", "dtb", "args_file"), boot_tool.SPLIT_FILES):
                self.assertEqual(entry[key], f"/boot/erhai/{name}/{filename}")
                self.assertTrue((self.root / entry[key].lstrip("/")).is_file())
            slot = boot_tool.split_state(self.boot) / name
            self.assertEqual(boot_tool.slot_release(slot), release)
            argv = ["erhai-boot", "--root", str(self.root), "guard-targets"]
            with (patch.object(sys, "argv", argv),
                  patch.object(sys, "stdin", [f"{boot_tool.KERNELS}/{release}/Image\n"]),
                  self.assertRaises(SystemExit) as result):
                boot_tool.main()
            self.assertEqual(result.exception.code, 1)
        (self.boot / "erhai/current/dtb").unlink()
        for _ in range(2):
            boot_tool.rollback_split(self.root, self.boot, self.new, self.old)
        self.assertEqual(boot_tool.slot_release(boot_tool.split_state(self.boot) / "current"), self.old)

    def test_unixnu_rejects_the_wrong_initramfs_and_restores_selection_on_io_error(self):
        self.prepare_split()
        self.split_install(self.old)
        previous = boot_tool.split_state(self.boot)
        with (patch.object(boot_tool.subprocess, "check_output", return_value="init\n"),
              self.assertRaisesRegex(ValueError, "does not include init and modules")):
            boot_tool.publish_split(self.root, self.boot, self.new, self.incoming)
        with (patch.object(boot_tool, "checkpoint", side_effect=[None, OSError("journal"), None]),
              self.assertRaisesRegex(OSError, "journal")):
            self.split_install(self.new)
        self.assertEqual(boot_tool.split_state(self.boot), previous)
        self.assertEqual(list(previous.parent.iterdir()), [previous])
        boot_tool.verify_slot(self.root, previous / "current")


if __name__ == "__main__":
    unittest.main()
