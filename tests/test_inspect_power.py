import runpy
import tempfile
import unittest
from pathlib import Path

snapshot = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/inspect-power.py'))['snapshot']


class PowerTest(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIn('No thermal zones visible', list(snapshot(root)))
            zone = root / 'class/thermal/thermal_zone0'
            device = zone.parent / 'cooling_device0'
            usb = root / 'class/power_supply/usb'
            for directory in (zone, device, usb):
                directory.mkdir(parents=True)
            (zone / 'policy').write_text('user_space')
            (zone / 'cdev0').symlink_to(device)
            (device / 'type').write_text('qcom-battmgr-charge')
            (usb / 'charge_contract').write_text('graded=1 verified_fcc_ua=0 serial=private')
            report = '\n'.join(snapshot(root))
            self.assertIn('Check which userspace', report)
            self.assertIn('devices=qcom-battmgr-charge', report)
            self.assertNotIn('not visible', report)
            self.assertIn('verified_fcc_ua=0', report)
            self.assertNotIn('private', report)
