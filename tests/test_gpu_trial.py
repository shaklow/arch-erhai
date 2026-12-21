from pathlib import Path
import runpy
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
