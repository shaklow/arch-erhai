"""Unit tests for the generic erhai-boot-healthy helper and service unit."""
import importlib.util
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packages/erhai-boot-switch/boot-healthy.py"
UNIT = ROOT / "packages/erhai-boot-switch/erhai-boot-healthy.service"

SPEC = importlib.util.spec_from_file_location("erhai_boot_healthy", SCRIPT)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class BootHealthyTests(unittest.TestCase):
    def test_unit_file_is_generic_multi_user(self):
        text = UNIT.read_text(encoding="utf-8")
        self.assertNotIn("Requires=display-manager.service", text)
        self.assertIn("WantedBy=multi-user.target", text)
        self.assertIn("After=", text)
        self.assertIn("sshd.service", text)
        self.assertIn("Type=exec", text)
        self.assertIn("ConditionPathExists=/dev/disk/by-partlabel/macos_nvram", text)

    def test_default_passes_with_sshd_alone(self):
        states = {
            "emergency.target": "inactive",
            "rescue.target": "inactive",
            "systemd-user-sessions.service": "active",
            "sshd.service": "active",
        }
        cleared = []
        sleeps = []
        cfg = MOD.load_config(None)
        active = MOD.run_health_check(
            cfg,
            boot_switch="/fake/boot-switch",
            get_state=lambda u: states.get(u, "inactive"),
            is_rw=lambda: True,
            sleep=sleeps.append,
            monotonic=lambda: 0.0,
            run_clear=cleared.append,
        )
        self.assertEqual(active, ("sshd.service",))
        self.assertEqual(cleared, ["/fake/boot-switch"])
        self.assertEqual(sleeps, [MOD.DEFAULT_SETTLE])

    def test_default_passes_with_desktop_when_sshd_disabled(self):
        states = {
            "emergency.target": "inactive",
            "rescue.target": "inactive",
            "systemd-user-sessions.service": "active",
            "sshd.service": "inactive",
            "umbriel-session.service": "active",
        }
        cleared = []
        cfg = MOD.load_config(None)
        cfg["settle"] = 0
        active = MOD.run_health_check(
            cfg,
            get_state=lambda u: states.get(u, "inactive"),
            is_rw=lambda: True,
            sleep=lambda _: None,
            monotonic=lambda: 0.0,
            run_clear=cleared.append,
        )
        self.assertEqual(active, ("umbriel-session.service",))
        self.assertEqual(len(cleared), 1)

    def test_waits_for_activating_service_before_settling(self):
        clock = [0.0]
        cleared = []

        def fake_sleep(sec):
            clock[0] += sec

        def get_state(unit):
            if unit == "systemd-user-sessions.service":
                return "active"
            if unit == "sshd.service":
                return "active" if clock[0] >= 2.0 else "activating"
            return "inactive"

        cfg = {"units": (), "any_units": MOD.DEFAULT_ANY_UNITS, "settle": 5, "wait": 10}
        active = MOD.run_health_check(
            cfg,
            get_state=get_state,
            is_rw=lambda: True,
            sleep=fake_sleep,
            monotonic=lambda: clock[0],
            run_clear=cleared.append,
        )
        self.assertEqual(active, ("sshd.service",))
        self.assertEqual(clock[0], 7.0)
        self.assertEqual(len(cleared), 1)

    def test_fails_if_service_crashes_during_settle(self):
        clock = [0.0]
        cleared = []

        def fake_sleep(sec):
            clock[0] += sec

        def get_state(unit):
            if unit == "systemd-user-sessions.service":
                return "active"
            if unit == "sshd.service":
                return "active" if clock[0] == 0.0 else "failed"
            return "inactive"

        cfg = {"units": (), "any_units": MOD.DEFAULT_ANY_UNITS, "settle": 10, "wait": 5}
        with self.assertRaisesRegex(RuntimeError, "after settle"):
            MOD.run_health_check(
                cfg,
                get_state=get_state,
                is_rw=lambda: True,
                sleep=fake_sleep,
                monotonic=lambda: clock[0],
                run_clear=cleared.append,
            )
        self.assertEqual(cleared, [])

    def test_blocks_rescue_emergency_and_readonly_root(self):
        cfg = {"units": (), "any_units": MOD.DEFAULT_ANY_UNITS, "settle": 0, "wait": 0}
        base = {
            "emergency.target": "inactive",
            "rescue.target": "inactive",
            "systemd-user-sessions.service": "active",
            "sshd.service": "active",
        }
        ok, _, reason = MOD.evaluate_health(cfg, get_state=lambda u: base.get(u, "inactive"), is_rw=lambda: False)
        self.assertFalse(ok)
        self.assertIn("read-only", reason)

        for target in ("emergency.target", "rescue.target"):
            states = dict(base, **{target: "active"})
            ok, _, reason = MOD.evaluate_health(cfg, get_state=lambda u: states.get(u, "inactive"), is_rw=lambda: True)
            self.assertFalse(ok)
            self.assertIn(target, reason)

        no_sessions = dict(base, **{"systemd-user-sessions.service": "inactive"})
        ok, _, reason = MOD.evaluate_health(cfg, get_state=lambda u: no_sessions.get(u, "inactive"), is_rw=lambda: True)
        self.assertFalse(ok)
        self.assertIn("systemd-user-sessions.service", reason)

    def test_custom_config_strict_units_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "boot-healthy.conf"
            path.write_text("# strict SSH check\nunits=sshd.service, systemd-logind.service\nsettle=20\nwait=10\n", encoding="utf-8")
            cfg = MOD.load_config(path)
            self.assertEqual(cfg["units"], ("sshd.service", "systemd-logind.service"))
            self.assertEqual(cfg["settle"], 20)
            self.assertEqual(cfg["wait"], 10)

            states = {
                "systemd-user-sessions.service": "active",
                "sshd.service": "active",
                "systemd-logind.service": "inactive",
                "denial.service": "active",
            }
            ok, _, reason = MOD.evaluate_health(cfg, get_state=lambda u: states.get(u, "inactive"), is_rw=lambda: True)
            self.assertFalse(ok)
            self.assertIn("systemd-logind.service=inactive", reason)

            path.write_text("settle=999\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                MOD.load_config(path)

            path.write_text("bogus=1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                MOD.load_config(path)


if __name__ == "__main__":
    unittest.main()
