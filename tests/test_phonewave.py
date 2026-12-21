from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SENSORS = ROOT / "packages/erhai-overrides/stock-sensors.py"


class PhonewaveIntegration(unittest.TestCase):
    def slot(self, reported, explicit=None):
        # Stub the installed Phonewave helper without reading any partitions.
        namespace = {"booted_slot": lambda: reported, "result": []}
        exec("def main(): result.append(booted_slot())", namespace)
        script = SENSORS.read_text()
        with patch.object(runpy, "run_path", return_value=namespace), \
             patch.object(Path, "exists", return_value=explicit is not None), \
             patch.object(Path, "read_text", return_value=explicit), \
             patch.object(sys, "argv", [str(SENSORS), "--dsp", "adsp", "/run/hexagonrpcd"]):
            exec(compile(script, str(SENSORS), "exec"), {})
        return namespace["result"]

    def test_sensor_data_source(self):
        self.assertEqual(self.slot("_b"), ["_b"])
        self.assertEqual(self.slot(""), ["_a"])
        self.assertEqual(self.slot("_a", "_b\n"), ["_b"])
        with self.assertRaises(SystemExit):
            self.slot("_b", "unknown")

    def test_android_boot_services_are_isolated(self):
        profile = ROOT / "profiles/phonewave"
        masks = set((profile / "masks").read_text().splitlines())
        self.assertTrue({"slot-success.service", "phonewave-flashed-packages.service",
                         "phonewave-tail-packages.service", "rtc-offset.service"} <= masks)
        excluded = (profile / "noextract.conf").read_text().split()
        self.assertIn("usr/bin/slot-success", excluded)
        self.assertIn("usr/lib/slot-success/*", excluded)
        self.assertNotIn("denial.service", masks)
        self.assertTrue(masks.isdisjoint({"sshd.service", "sshd.socket"}))
