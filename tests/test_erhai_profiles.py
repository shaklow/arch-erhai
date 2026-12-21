import configparser
from pathlib import Path
import re
import unittest

PKG = Path(__file__).resolve().parents[1] / 'packages/erhai-overrides'
CPU = '/sys/devices/system/cpu/cpufreq'
GPU = '/sys/class/devfreq/3d00000.gpu/max_freq'
FLOORS = {'power-saver': (384000, 1017600), 'balanced': (1785600, 1689600),
          'performance': (2918400, 2841600)}


def config(name):
    cfg = configparser.ConfigParser()
    cfg.read_string((PKG / name).read_text())
    return cfg


class ErhaiProfiles(unittest.TestCase):
    def test_same_modes_on_battery_and_ac(self):
        cfg = config('erhai-ppd.conf')
        self.assertEqual(cfg['main']['default'], 'balanced')
        for key in ('profiles', 'battery'):
            self.assertEqual(dict(cfg[key]), {mode: 'erhai-' + mode for mode in FLOORS})

    def test_recommendation(self):
        cfg = config('erhai-recommend.conf')
        pattern = cfg['erhai-balanced']['/proc/device-tree/compatible']
        self.assertRegex('oneplus,erhai\x00qcom,sm8750\x00', pattern)
        self.assertIsNone(re.match(pattern, 'oneplus,erhai-other\x00qcom,sm8750\x00'))

    def test_only_cpu_floors_and_saver_gpu_cap(self):
        for mode, (cpu0, cpu6) in FLOORS.items():
            cfg = config(f'erhai-{mode}.conf')
            self.assertEqual(cfg.sections(), ['main', 'sysfs'])
            self.assertEqual(set(cfg['main']), {'summary'})
            expected = {f'{CPU}/policy0/scaling_min_freq': str(cpu0),
                        f'{CPU}/policy6/scaling_min_freq': str(cpu6)}
            if mode == 'power-saver':
                expected[GPU] = '342000000'
            self.assertEqual(dict(cfg['sysfs']), expected)
