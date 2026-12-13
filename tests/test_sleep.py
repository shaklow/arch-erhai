import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PKG = Path(__file__).resolve().parents[1] / "packages/erhai-overrides"
spec = importlib.util.spec_from_file_location("sleep_policy", PKG / "sleep.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


class SleepTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        policy.ETC = self.root / "etc/systemd"
        policy.LIB = self.root / "usr/lib/erhai"
        policy.POWER = self.root / "sys/power"
        for path in (policy.ETC, policy.LIB, policy.POWER):
            path.mkdir(parents=True)
        for file in policy.FILES.values():
            shutil.copyfile(PKG / file, policy.LIB / file)
        (policy.POWER / "state").write_text("freeze mem")
        (policy.POWER / "mem_sleep").write_text("[s2idle] deep")

    def test_modes(self):
        self.assertEqual(policy.selected(), ())
        for action in ("manual", "enable", "enable", "manual", "disable", "disable"):
            policy.configure(action)
            self.assertEqual(policy.selected(), policy.PROFILES[action])
            for name in policy.selected():
                self.assertTrue((policy.ETC / name).samefile(policy.LIB / policy.FILES[name]))

    def test_no_clobber(self):
        path = policy.ETC / policy.LID
        path.parent.mkdir()
        path.write_text("local")
        for action in ("enable", "disable"):
            with self.assertRaises(ValueError):
                policy.configure(action)
        self.assertEqual(path.read_text(), "local")
        self.assertFalse((policy.ETC / policy.SLEEP).is_symlink())

    def test_unsupported_kernel_can_still_disable(self):
        policy.configure("manual")
        (policy.POWER / "mem_sleep").write_text("[deep]")
        with self.assertRaises(ValueError):
            policy.configure("enable")
        policy.configure("disable")
        self.assertEqual(policy.selected(), ())

    def test_failed_lid_write_rolls_back(self):
        (policy.ETC / policy.LID).parent.touch()
        with self.assertRaises(OSError):
            policy.configure("enable")
        self.assertFalse((policy.ETC / policy.SLEEP).is_symlink())

    @unittest.skipUnless(shutil.which("systemd-analyze"), "needs systemd-analyze")
    def test_merged_policy(self):
        def merged(name):
            text = subprocess.check_output(
                ["systemd-analyze", "--root", str(self.root), "cat-config", "systemd/" + name],
                text=True)
            return dict(line.split("=", 1) for line in text.splitlines()
                        if line and line[0].isalpha() and "=" in line)

        for name, data in (("sleep.conf", "[Sleep]\nAllowSuspend=no\n"),
                           ("logind.conf", "[Login]\nHandleLidSwitch=lock\nHandlePowerKey=ignore\n")):
            folder = self.root / "usr/lib/systemd" / (name + ".d")
            folder.mkdir(parents=True)
            (folder / "70-phone.conf").write_text(data)
        policy.configure("manual")
        self.assertEqual(merged("logind.conf")["HandleLidSwitch"], "lock")
        self.assertEqual(merged("sleep.conf")["AllowSuspend"], "yes")
        policy.configure("enable")
        self.assertEqual(merged("sleep.conf"), dict(
            AllowSuspend="yes", AllowHibernation="no", AllowHybridSleep="no",
            AllowSuspendThenHibernate="no", SuspendState="mem", MemorySleepMode="s2idle"))
        self.assertEqual(merged("logind.conf"), dict(
            HandleLidSwitch="suspend", HandlePowerKey="ignore",
            HandleLidSwitchExternalPower="lock", HandleLidSwitchDocked="ignore",
            LidSwitchIgnoreInhibited="no"))
        policy.configure("disable")
        self.assertEqual(merged("sleep.conf")["AllowSuspend"], "no")
        self.assertEqual(merged("logind.conf")["HandleLidSwitch"], "lock")
