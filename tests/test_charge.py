import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "charge", Path(__file__).resolve().parents[1] / "packages/erhai-overrides/charge.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


class ChargeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for key in ("BAT", "PUMP", "USB", "STATE"):
            path = Path(tmp.name) / key
            path.mkdir()
            setattr(c, key, path)
        self.policy = c.BAT / "charge_behaviour"
        self.pump = c.PUMP / "charge_types"
        self.end = c.BAT / "charge_control_end_threshold"
        self.policy.write_text("[auto] inhibit-charge force-discharge")
        self.pump.write_text("Standard [Fast]")
        self.end.write_text("100")
        (c.PUMP / "online").write_text("0")

    def test_restore_independent_preferences(self):
        c.update("limit", 80)
        c.update("pause")
        self.policy.write_text("auto")
        self.pump.write_text("Fast")
        self.end.write_text("100")
        c.update("restore")
        self.assertEqual((c.read(self.pump), c.read(self.policy), c.read(self.end)),
                         ("Standard", "inhibit-charge", "80"))
        c.update("plc")
        self.assertEqual((c.read(self.pump), c.read(self.policy)), ("Fast", "inhibit-charge"))
        c.update("standard")
        self.assertEqual((c.read(self.pump), c.read(self.policy)), ("Standard", "auto"))
        c.update("auto")
        self.assertEqual(c.read(self.end), "80")
        c.update("limit", 100)
        self.policy.write_text("inhibit-charge")
        c.update("restore")
        self.assertEqual(c.read(self.policy), "inhibit-charge")

    @patch.object(c.time, "sleep")
    def test_pump_timeout_rolls_back(self, sleep):
        (c.PUMP / "online").write_text("1")
        with self.assertRaisesRegex(OSError, "still online"):
            c.update("pause")
        self.assertEqual(c.read(self.pump), "Fast")
        self.assertEqual(c.read(self.policy), "auto")
        self.assertFalse((c.STATE / "mode").exists())

    def test_no_partial_restore(self):
        self.pump.unlink()
        with self.assertRaises(FileNotFoundError):
            c.apply("pause", 80)
        self.assertEqual(c.read(self.end), "100")

    def test_reject_invalid_or_conflicting_controls(self):
        for limit in (0, 19, 101):
            with self.assertRaises(ValueError):
                c.update("limit", limit)
        self.policy.write_text("auto [force-discharge]")
        with self.assertRaises(ValueError):
            c.update("pause")
        self.assertEqual(c.read(self.pump), "Fast")
        self.assertEqual(c.read(self.end), "100")

    def test_signed_power(self):
        (c.BAT / "voltage_now").write_text("4000000")
        (c.BAT / "current_now").write_text("-1500000")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            c.show()
        self.assertIn("Battery net -6.00 W", out.getvalue())

    def test_ubuntu_manager_owns_routes(self):
        mode = c.USB / "erhai_mode"
        mode.write_text("auto")
        self.pump.unlink()
        for action in ("plc", "pause", "standard", "auto", "plc"):
            c.update(action)
            self.assertEqual(c.read(mode), action)
        mode.write_text("auto")
        c.update("restore")
        self.assertEqual(c.read(mode), "plc")
        self.assertFalse(self.pump.exists())
        self.assertEqual(c.read(self.policy), "auto")
        (c.USB / "charge_contract").write_text("plc_active=0")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            c.show()
        self.assertIn("Requested mode plc", out.getvalue())
        self.assertIn("plc_active=0", out.getvalue())

    def test_floor_recovery_preserves_user_request(self):
        (c.USB / "erhai_mode").write_text("pause")
        fields = "floor_low=1 floor_valid=1 floor_recovery=1 plc_active=0"
        (c.USB / "charge_contract").write_text(fields)
        self.policy.write_text("inhibit-charge")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            c.show()
        self.assertIn("Requested mode pause", out.getvalue())
        self.assertIn(fields, out.getvalue())
        self.assertEqual(c.read(self.policy), "inhibit-charge")
        self.assertFalse((c.STATE / "mode").exists())

    def test_unknown_kernel_policy(self):
        (c.USB / "erhai_mode").write_text("unknown")
        with self.assertRaises(ValueError):
            c.update("plc")
        self.assertFalse((c.STATE / "mode").exists())

    def test_polkit_policy_and_rule(self):
        import xml.etree.ElementTree as ET

        pkg_dir = Path(__file__).resolve().parents[1] / "packages/erhai-overrides"
        policy_path = pkg_dir / "one.erenche.erhai.charge.policy"
        rule_path = pkg_dir / "50-erhai-charge.rules"
        root = ET.fromstring(policy_path.read_text(encoding="utf-8"))
        action = root.find("./action[@id='one.erenche.erhai.charge']")
        self.assertIsNotNone(action)
        exec_path = action.find("./annotate[@key='org.freedesktop.policykit.exec.path']")
        self.assertIsNotNone(exec_path)
        self.assertEqual(exec_path.text, "/usr/bin/erhai-charge")
        rule = rule_path.read_text(encoding="utf-8")
        self.assertIn("one.erenche.erhai.charge", rule)
        self.assertIn('subject.isInGroup("wheel")', rule)
        self.assertIn("polkit.Result.YES", rule)

