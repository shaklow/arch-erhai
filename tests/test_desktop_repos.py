import subprocess
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).resolve().parents[1] / "profiles/denial/repos/enable.sh"
ORIGINAL = "[options]\nArchitecture = auto\n[core]\nInclude = /etc/pacman.d/mirrorlist\n"


class DesktopRepos(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "pacman.conf"
        self.path.write_text(ORIGINAL)

    def enable(self, fail_key=False):
        # Substitute only the target's two pacman tools. Never touch the host keyring.
        return subprocess.run(["bash", "-c", r'''
source "$1"
pacman-conf() { sed -n 's/^\[\(.*\)\]$/\1/p' "$2"; }
fail=$3
pacman-key() { [[ $fail == no ]]; }
enable_repos "$2"
''', "test", HELPER, self.path, "yes" if fail_key else "no"], capture_output=True)

    def test_repeat_and_priority(self):
        for _ in range(2):
            result = self.enable()
            self.assertEqual(result.returncode, 0, result.stderr)
        conf = self.path.read_text()
        self.assertEqual(conf.count("[denial]"), 1)
        self.assertEqual(conf.count("[myarchrepo]"), 1)
        self.assertEqual(conf.count("SigLevel = Required\n"), 2)
        self.assertLess(conf.index("[myarchrepo]"), conf.index("[denial]"))
        self.assertLess(conf.index("[denial]"), conf.index("[core]"))
        self.assertNotIn("denial-phone", conf)
        self.assertEqual(Path(str(self.path) + ".before-erhai").read_text(), ORIGINAL)

    def test_failed_import_preserves_config(self):
        self.assertNotEqual(self.enable(fail_key=True).returncode, 0)
        self.assertEqual(self.path.read_text(), ORIGINAL)

    def test_reject_full_phone_feed(self):
        conf = ORIGINAL + "[denial-phone]\n"
        self.path.write_text(conf)
        self.assertNotEqual(self.enable().returncode, 0)
        self.assertEqual(self.path.read_text(), conf)
