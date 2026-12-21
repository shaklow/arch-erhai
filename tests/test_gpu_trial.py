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


class GpuTrial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.gpu = Path(tmp.name)
        self.stock = {
            'available_frequencies': '160000000 222000000 342000000 389000000 443000000 '
                                     '525000000 607000000 660000000 734000000 832000000 '
                                     '900000000 967000000 1050000000 1100000000',
            'governor': 'simple_ondemand', 'min_freq': '160000000',
            'max_freq': '1100000000', 'polling_interval': '50',
        }
        for name, value in self.stock.items():
            (self.gpu / name).write_text(value)

    def snapshot(self):
        return {p.name: p.read_text().strip() for p in self.gpu.iterdir()}

    def test_single_parameter(self):
        for mode, expected in [('gpu-poll-10', {'polling_interval': '10'}),
                               ('gpu-min-342', {'min_freq': '342000000'}),
                               ('gpu-min-525', {'min_freq': '525000000'})]:
            with trial['gpu_trial'](self.gpu, mode):
                self.assertEqual(self.snapshot(), self.stock | expected)
            self.assertEqual(self.snapshot(), self.stock)

    def test_cancel(self):
        for mode in trial['GPU_TRIALS']:
            with self.assertRaises(KeyboardInterrupt):
                with trial['gpu_trial'](self.gpu, mode):
                    raise KeyboardInterrupt
            self.assertEqual(self.snapshot(), self.stock)

    def test_conflicts(self):
        for name, bad in [('max_freq', '342000000'), ('polling_interval', '25'),
                          ('governor', 'userspace'), ('available_frequencies', '160000000')]:
            (self.gpu / name).write_text(bad)
            with self.assertRaises(ValueError):
                with trial['gpu_trial'](self.gpu, 'gpu-min-525'):
                    self.fail('Invalid policy accepted')
            self.assertEqual(self.snapshot(), self.stock | {name: bad})
            (self.gpu / name).write_text(self.stock[name])

    def test_boost_is_not_saved_as_minimum(self):
        (self.gpu / 'min_freq').write_text('660000000')
        with patch('time.monotonic', side_effect=[0, 3]), self.assertRaises(RuntimeError):
            with trial['gpu_trial'](self.gpu, 'gpu-min-342'):
                self.fail('Saved transient boost')
        self.assertEqual(self.snapshot()['min_freq'], '660000000')

    def test_leave_external_interval(self):
        with self.assertRaisesRegex(RuntimeError, 'externally'):
            with trial['gpu_trial'](self.gpu, 'gpu-poll-10'):
                (self.gpu / 'polling_interval').write_text('20')
        self.assertEqual(self.snapshot()['polling_interval'], '20')
