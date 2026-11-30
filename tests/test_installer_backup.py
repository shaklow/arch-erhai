import json
from pathlib import Path
import subprocess
import tempfile
import unittest


INSTALLER = Path(__file__).resolve().parents[1] / "installer/erhai-plan"


class InstallerBackupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.backup = self.root / "erhai-b.tar"
        self.observations = self.root / "observations.json"
        self.observations.write_text(json.dumps({
            "model": "OPD2413", "device": "erhai", "platform": "sun", "android_build": "fixture",
        }))
        self.layout = self.root / "layout.json"
        self.layout.write_text('{"partitiontable":{"label":"gpt","partitions":[]}}')
        for name in ("boot", "init_boot", "vendor_boot"):
            (self.root / f"{name}_b.img").write_bytes(f"fixture {name}".encode())

    def create(self):
        return subprocess.run([
            INSTALLER, "backup", self.observations, "--slot", "b", "--images", self.root,
            "--layout", self.layout, "--output", self.backup,
        ], text=True, capture_output=True)

    def verify(self):
        return subprocess.run(
            [INSTALLER, "verify-backup", self.backup], text=True, capture_output=True,
        )

    def test_complete_backup_can_be_verified_and_is_not_overwritten(self):
        create = self.create()
        self.assertEqual(create.returncode, 0, create.stderr)
        verify = self.verify()
        self.assertEqual(verify.returncode, 0, verify.stderr)
        self.assertEqual(json.loads(verify.stdout)["slot"], "b")
        saved = self.backup.read_bytes()
        self.assertNotEqual(self.create().returncode, 0)
        self.assertEqual(self.backup.read_bytes(), saved)

    def test_modified_file_in_backup_is_detected(self):
        self.assertEqual(self.create().returncode, 0)
        before = self.backup.read_bytes()
        self.backup.write_bytes(before.replace(b"fixture boot", b"damaged boot", 1))
        verify = self.verify()
        self.assertNotEqual(verify.returncode, 0)
        self.assertIn("backup checksum or size mismatch for boot_b.img", verify.stderr)

    def test_incomplete_triplet_does_not_publish_a_backup(self):
        (self.root / "vendor_boot_b.img").unlink()
        self.assertNotEqual(self.create().returncode, 0)
        self.assertFalse(self.backup.exists())


if __name__ == "__main__":
    unittest.main()
