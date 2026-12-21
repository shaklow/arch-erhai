from pathlib import Path
import runpy
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr
import io
import tempfile
import unittest

trial = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/erhai-gpu-trial.py'))


class DeviceTree(unittest.TestCase):
    def test_erhai_string_list(self):
        compatible = bytes([0]).join([b'oneplus,erhai', b'qcom,sm8750', b''])
        self.assertTrue(trial['is_erhai'](compatible))

    def test_reject_other_boards(self):
        for name in (b'qcom,sm8750', b'oneplus,erhai-other', b''):
            self.assertFalse(trial['is_erhai'](name + bytes([0])))


class CpuTrial(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cpu = Path(folder.name)
        for name, freq in trial['FLOORS'].items():
            p = self.cpu / name
            p.mkdir()
            (p / 'scaling_min_freq').write_text('1000000\n')
            (p / 'scaling_max_freq').write_text('3000000\n')
            (p / 'scaling_governor').write_text('schedutil\n')
            (p / 'scaling_available_frequencies').write_text(f'1000000 {freq} 3000000\n')

    def floors(self):
        return [int((self.cpu / p / 'scaling_min_freq').read_text()) for p in trial['FLOORS']]

    def test_delayed_policy_updates(self):
        path = self.cpu / 'policy0/scaling_min_freq'
        with patch.dict(trial['set_floor'].__globals__, value=lambda _: next(readings)), \
                patch('time.sleep') as sleep:
            readings = iter(['1000000', '1785600', '1785600', '1785600', '1000000'])
            trial['set_floor'](path, 1785600)
            trial['restore'](path, 1000000, 1785600)
            self.assertEqual(sleep.call_count, 2)
        self.assertEqual(self.floors(), [1000000, 1000000])

    def test_timeout(self):
        path = self.cpu / 'policy0/scaling_min_freq'
        with patch.dict(trial['set_floor'].__globals__, value=lambda _: '1000000'), \
                patch('time.monotonic', side_effect=[0, 2]), self.assertRaisesRegex(RuntimeError, 'still 1000000'):
            trial['set_floor'](path, 1785600)

    def test_preserve_error(self):
        with self.assertRaisesRegex(RuntimeError, 'initial error.*Restore failed'):
            with trial['cpu_trial'](self.cpu):
                (self.cpu / 'policy6/scaling_min_freq').write_text('1500000')
                raise OSError('initial error')
        self.assertEqual(self.floors(), [1000000, 1500000])

    def test_missing_sensor_does_not_end_trial(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch('time.sleep'), \
                patch('time.monotonic', side_effect=[0, 0, 30, 179.9, 180]):
            trial['sample'](self.cpu, self.cpu, self.cpu / 'temp', 180)
        self.assertEqual(len(out.getvalue().splitlines()), 4)
        self.assertIn('Trial completed: 180.0s', err.getvalue())
        self.assertEqual(err.getvalue().count('Missing sample'), 4)

    def test_normal_completion(self):
        with trial['cpu_trial'](self.cpu):
            self.assertEqual(self.floors(), [1785600, 1689600])
        self.assertEqual(self.floors(), [1000000, 1000000])

    def test_interrupted(self):
        with self.assertRaises(KeyboardInterrupt):
            with trial['cpu_trial'](self.cpu):
                self.assertEqual(self.floors(), [1785600, 1689600])
                raise KeyboardInterrupt
        self.assertEqual(self.floors(), [1000000, 1000000])

    def test_other_manager(self):
        with self.assertRaisesRegex(RuntimeError, 'externally'):
            with trial['cpu_trial'](self.cpu):
                (self.cpu / 'policy6/scaling_min_freq').write_text('1500000')
        self.assertEqual(self.floors(), [1000000, 1500000])

    def test_limited(self):
        (self.cpu / 'policy6/scaling_max_freq').write_text('1400000')
        with self.assertRaises(ValueError):
            with trial['cpu_trial'](self.cpu):
                self.fail('Conflicting policy accepted')
        self.assertEqual(self.floors(), [1000000, 1000000])
