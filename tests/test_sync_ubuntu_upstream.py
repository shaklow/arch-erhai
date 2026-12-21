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
        self.head = f"repos/{SYNC['KERNEL']}/commits/{self.pin['ref']}"
        self.api = {self.head: {"sha": self.pin["commit"]}}
        self.files = {}
        self.context = patch.dict(CHECK.__globals__, {
            "github": self.api.__getitem__, "file_at": lambda *key: self.files[key],
        })
        self.context.start()
        self.addCleanup(self.context.stop)

    def test_current(self):
        self.assertEqual(CHECK(REPO)[0], {})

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
        lts = int((REPO / PATH).read_text().split("pkgbase=linux-erhai-lts", 1)[1].split("pkgrel=", 1)[1].splitlines()[0])
        self.assertIn(f"_release={v}-perpetua-erhai-lts-{lts+1}\n", changes[PATH])
        self.assertEqual(lock["denial_firmware"], self.lock["denial_firmware"])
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
        self.assertIn(f"_release={version}-perpetua-erhai-lts-1\n", changes[PATH])
        self.assertEqual(json.loads(changes["sources.lock"])["perpetua_kernel"]["base"], base)

    def test_reject_series_change(self):
        self.kernel("99.1.0")
        with self.assertRaises(ValueError):
            CHECK(REPO)
