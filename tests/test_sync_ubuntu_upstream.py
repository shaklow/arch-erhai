import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


REPO = Path(__file__).resolve().parents[1]
SYNC = runpy.run_path(str(REPO / "scripts/sync-ubuntu-upstream.py"))
PROPOSE = SYNC["proposed_files"]


class UbuntuUpstreamTests(unittest.TestCase):
    def test_new_release_pins_kernel_and_firmware_and_changes_package_abi(self):
        commit = "1" * 40
        kernel_sha = "2" * 40
        base_sha = "3" * 40
        manifest = json.dumps({"files": [
            {"install": "qca/gngbtfw20.mbn", "sha256": "a" * 64},
            {"install": "qca/gngbtnv20.bin", "sha256": "b" * 64},
        ]}).encode()
        kernel_source = json.dumps({"kernel": {
            "commit": kernel_sha, "branch": "main", "baseline_tag": "v7.5-rc1",
            "repository": "https://github.com/yzddmr6/linux-sm8750",
            "board_dts": "arch/arm64/boot/dts/qcom/sm8750-erhai.dts",
        }}).encode()
        stub_files = {
            (SYNC["UBUNTU"], "kernel/source.json", commit): kernel_source,
            (SYNC["UBUNTU"], "packaging/firmware-manifest.json", commit): manifest,
            (SYNC["KERNEL"], "Makefile", kernel_sha): b"VERSION = 7\nPATCHLEVEL = 5\nSUBLEVEL = 0\nEXTRAVERSION = -rc1\n",
            (SYNC["KERNEL"], "arch/arm64/configs/erhai-firstboot.config", kernel_sha): b'CONFIG_LOCALVERSION="-erhai-dev"\n',
        }
        api = {
            "repos/yzddmr6/onepluspad-2pro-mainline/commits/v1.1.0": {"sha": commit},
            "repos/yzddmr6/linux-sm8750/commits/v7.5-rc1": {"sha": base_sha},
        }
        lock = json.loads((REPO / "sources.lock").read_text())
        with patch.dict(PROPOSE.__globals__, {
            "github": api.__getitem__, "file_at": lambda *key: stub_files[key],
        }):
            changes = PROPOSE(REPO, lock, "v1.1.0")
        self.assertEqual(lock["ubuntu_kernel"]["commit"], kernel_sha)
        self.assertEqual(lock["ubuntu_kernel"]["base"], base_sha)
        self.assertEqual(lock["ubuntu_firmware"]["commit"], commit)
        self.assertEqual(lock["ubuntu_firmware"]["manifest_sha256"], SYNC["checksum"](manifest))
        self.assertIn("_release=7.5.0-rc1-erhai-dev-arch-erhai-u1.1.0", changes["packages/linux-erhai/PKGBUILD"])
        self.assertIn("LOCALVERSION=-arch-erhai-u1.1.0", changes["scripts/build-kernel.sh"])
        stager = changes["packages/erhai-firmware-local/stage-firmware.py"]
        self.assertIn(SYNC["checksum"](manifest), stager)
        self.assertIn(SYNC["checksum"](stager.encode()), changes["packages/erhai-firmware-local/PKGBUILD"])
