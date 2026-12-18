import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


REPO = Path(__file__).resolve().parents[1]
SYNC = runpy.run_path(str(REPO / "scripts/sync-ubuntu-upstream.py"))
CHECK = SYNC["check"]
PATH = "packages/linux-erhai/PKGBUILD"


class UpstreamTests(unittest.TestCase):
    def setUp(self):
        self.lock = json.loads((REPO / "sources.lock").read_text())
        self.pin = self.lock["perpetua_kernel"]
        self.fw = self.lock["ubuntu_firmware"]["ref"]
        self.head = f"repos/{SYNC['KERNEL']}/commits/{self.pin['ref']}"
        self.latest = f"repos/{SYNC['UBUNTU']}/releases/latest"
        self.api = {self.head: {"sha": self.pin["commit"]}, self.latest: {"tag_name": self.fw}}
        self.files = {}
        self.context = patch.dict(CHECK.__globals__, {
            "github": self.api.__getitem__, "file_at": lambda *key: self.files[key],
        })
        self.context.start()
        self.addCleanup(self.context.stop)

    def test_current(self):
        self.assertEqual(CHECK(REPO)[0], {})

    def test_firmware_only(self):
        tag = "v99.1.0"
        sha = "1" * 40
        self.api[self.latest] = {"tag_name": tag}
        self.api[f"repos/{SYNC['UBUNTU']}/commits/{tag}"] = {"sha": sha}
        manifest = json.dumps({"files": [
            {"install": path, "sha256": "a" * 64} for path in SYNC["REQUIRED_FIRMWARE"]
        ]}).encode()
        self.files[SYNC["UBUNTU"], "packaging/firmware-manifest.json", sha] = manifest
        changes, _ = CHECK(REPO)
        lock = json.loads(changes["sources.lock"])
        self.assertEqual(lock["perpetua_kernel"], self.pin)
        self.assertEqual(lock["ubuntu_firmware"]["commit"], sha)
        self.assertNotIn(PATH, changes)
        stager = changes["packages/erhai-firmware-local/stage-firmware.py"]
        self.assertIn(SYNC["checksum"](manifest), stager)
        self.assertIn(SYNC["checksum"](stager.encode()), changes["packages/erhai-firmware-local/PKGBUILD"])

    def kernel(self, version):
        sha = "2" * 40
        self.api[self.head] = {"sha": sha}
        major, minor, sub = version.split(".")
        self.files[SYNC["KERNEL"], "Makefile", sha] = (
            f"VERSION = {major}\nPATCHLEVEL = {minor}\nSUBLEVEL = {sub}\nEXTRAVERSION =\n"
        ).encode()
        return sha

    def test_same_release_keeps_firmware_and_rotates_modules(self):
        v = self.pin["base_version"]
        sha = self.kernel(v)
        changes, _ = CHECK(REPO)
        lock = json.loads(changes["sources.lock"])
        self.assertEqual(lock["perpetua_kernel"]["commit"], sha)
        self.assertIn(f'BASE = "{sha}"', changes["charging/stage.py"])
        testing = int((REPO / PATH).read_text().split("pkgrel=")[2].splitlines()[0])
        self.assertIn(f"_release={v}-perpetua-erhai-testing-{testing+1}\n", changes[PATH])
        self.assertEqual(lock["ubuntu_firmware"], self.lock["ubuntu_firmware"])
        rel = int((REPO / PATH).read_text().split("pkgrel=")[1].splitlines()[0])
        self.assertIn(f"_release={v}-perpetua-erhai-{rel+1}\n", changes[PATH])

    def test_new_stable_requires_ancestor(self):
        version = self.pin["base_version"].rsplit(".", 1)[0] + ".999"
        sha = self.kernel(version)
        base = "3" * 40
        self.api[f"repos/gregkh/linux/commits/v{version}"] = {"sha": base}
        key = f"repos/{SYNC['KERNEL']}/compare/{base}...{sha}?per_page=1"
        self.api[key] = {"status": "diverged"}
        with self.assertRaises(ValueError):
            CHECK(REPO)
        self.api[key] = {"status": "ahead"}
        changes, _ = CHECK(REPO)
        self.assertIn(f"pkgver={version}\npkgrel=1\n_release={version}-perpetua-erhai-1", changes[PATH])
        self.assertIn(f"_release={version}-perpetua-erhai-testing-1\n", changes[PATH])
        self.assertEqual(json.loads(changes["sources.lock"])["perpetua_kernel"]["base"], base)

    def test_reject_series_change(self):
        self.kernel("99.1.0")
        with self.assertRaises(ValueError):
            CHECK(REPO)
