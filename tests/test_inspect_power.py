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

    def test_floor_and_protocol_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            usb = root / 'class/power_supply/qcom-battmgr-usb'
            usb.mkdir(parents=True)
            fields = ('floor_low=1 floor_valid=1 floor_recovery=1 plc_active=0 '
                      'protocol=none pump=0 buck_enable=1 btb_valid=1 cooling=0')
            (usb / 'charge_contract').write_text(fields + ' serial=private floor_private=private')
            self.assertIn(fields, list(snapshot(root)))
            for route in ('supervooc', 'ufcs', 'pps'):
                (usb / 'charge_contract').write_text(f'protocol={route} floor_recovery=0')
                self.assertIn(f'protocol={route} floor_recovery=0', list(snapshot(root)))

    def test_native_ufcs_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            attr = root / 'class/power_supply/sc8547-svooc/device/ufcs_session'
            attr.parent.mkdir(parents=True)
            for value in ('disabled', 'idle', 'transition', 'active'):
                attr.write_text(value + '\n')
                self.assertIn(f'ufcs_session={value}', list(snapshot(root)))
            attr.write_text('unknown data')
            self.assertFalse(any('ufcs_session' in line for line in snapshot(root)))
