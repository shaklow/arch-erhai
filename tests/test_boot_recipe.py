"""Verify boot inputs before scheduling expensive native package builds."""
import hashlib
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BootRecipe(unittest.TestCase):
    def test_installed_files_match_recipe(self):
        package = ROOT / "packages/erhai-boot"
        lines = subprocess.check_output([
            "bash", "-ec",
            'source "$1"; for i in "${!source[@]}"; do echo "${sha256sums[i]} ${source[i]}"; done',
            "_", package / "PKGBUILD",
        ], text=True).splitlines()
        self.assertTrue(lines)
        for line in lines:
            digest, name = line.split()
            with self.subTest(name=name):
                matches = [base / name for base in (package, ROOT / "boot/uki", ROOT / "boot/unixnu")
                           if (base / name).is_file()]
                self.assertEqual(len(matches), 1)
                self.assertEqual(hashlib.sha256(matches[0].read_bytes()).hexdigest(), digest)
