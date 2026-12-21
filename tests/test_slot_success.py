import gzip
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'packages/erhai-overrides'
spec = importlib.util.spec_from_file_location('slot', PKG/'slot-success.py')
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class SlotSuccess(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.table = {'a': s.flags('GUID:48,49,50,52,53'), 'b': s.flags('GUID:49,51,52,53,54')}
        self.record = {'slot': 'a', 'boot': 'enrolled'}

    def test_slots(self):
        self.assertEqual(s.select(self.table, ['a']), 'a')
        with self.assertRaises(ValueError):
            s.select(self.table, ['b'])
        for a, b in [({50}, {50}), (set(), set()), ({50, 55}, set())]:
            with self.assertRaises(ValueError):
                s.select(dict(a=a, b=b), [])

    def test_misc(self):
        data = bytearray(32832)
        with self.assertRaises(ValueError):
            s.check_misc(data, 0x0c)
        for state in (1, 2, 3, 255):
            struct.pack_into('<BIB', data, 32768, 2, 0x56740ab0, state)
            with self.assertRaises(ValueError):
                s.check_misc(data, 0x0c)
        data[32773] = 0
        for mask in (8, 10, 12, 14):
            self.assertEqual(s.check_misc(data, mask), 'NONE')
        for start in (0, 64):
            data[start] = 1
            with self.assertRaises(ValueError):
                s.check_misc(data, 0x0c)
            data[start] = 0

    def test_cancelled_only_without_android(self):
        data = bytearray(32832)
        struct.pack_into('<BIB', data, 32768, 2, 0x56740ab0, 4)
        for mask in (8, 12):
            self.assertEqual(s.check_misc(data, mask), 'CANCELLED')
        for mask in (0, 2, 4, 10, 14, 24):
            with self.assertRaisesRegex(ValueError, 'CANCELLED'):
                s.check_misc(data, mask)
        data[0] = 1
        with self.assertRaisesRegex(ValueError, 'recovery'):
            s.check_misc(data, 12)

    def test_stage(self):
        kernel = bytearray(8192)
        kernel[56:60] = b'ARMd'
        kernel[4100:4116] = b'STAGE0-META-V1\0\0'
        struct.pack_into('<QIIQQ', kernel, 4116, 4096, 0, 1, 5000, 1024)
        struct.pack_into('<I', kernel, 4, 0x140003ff)
        header = bytearray(4096)
        header[:8] = b'ANDROID!'
        for version, payload in [(2, kernel), (4, gzip.compress(kernel))]:
            struct.pack_into('<I', header, 8, len(payload))
            struct.pack_into('<I', header, 40, version)
            s.check_stage(header+payload, True)
            with self.assertRaises(ValueError):
                s.check_stage(header+payload, False)
        kernel[4] = 0
        with self.assertRaises(ValueError):
            s.check_stage(header+kernel, True)

    def test_ssh_required(self):
        mask = self.root/'mask'
        with patch.object(s, 'MASK', mask), patch.object(s.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'masked'):
                s.preflight()
            mask.symlink_to('/dev/null')
            run.return_value.returncode = 1
            with self.assertRaisesRegex(ValueError, 'sshd'):
                s.preflight()
            run.assert_called_once_with(['systemctl', 'is-active', '--quiet', 'sshd.service'])

    def test_migrate(self):
        config = self.root/'noextract'
        config.write_text((ROOT/'profiles/phonewave/noextract.conf').read_text()+'NoExtract = custom\n')
        with patch.object(s, 'EXCLUSIONS', config), patch.object(s, 'output', return_value='slot-success'), \
             patch.object(s.os, 'access', side_effect=[False, True, True]), patch.object(s.subprocess, 'run') as run:
            s.migrate()
            run.assert_called_once_with(['pacman', '-S', 'denial-phone/slot-success'], check=True)
            self.assertTrue(config.read_text().endswith(s.NEW+'\nNoExtract = custom\n'))
            config.write_text('custom')
            with self.assertRaises(ValueError):
                s.migrate()

    def test_guarded_write(self):
        record = self.root/'approved'
        record.write_text(json.dumps(self.record))
        marked = {'a': {50, 54}, 'b': {54}}
        with patch.multiple(s, ENROLLED=record, HEALTH=PKG/'slot-success.conf',
                            boot_slot=lambda t: s.select(t, []), output=lambda *args: 'a',
                            preflight=lambda: (self.record, False, 'NONE')), \
             patch.object(s, 'slots', return_value=self.table) as read, \
             patch.object(s.time, 'sleep'), patch.object(s.subprocess, 'run') as run:
            mark = call([s.TOOL, 'mark'], check=True)
            run.return_value = Mock(stdout='degraded')
            with self.assertRaisesRegex(ValueError, 'healthy'):
                s.apply()
            run.return_value.stdout = 'running'
            self.record['boot'] = 'new'
            with self.assertRaisesRegex(ValueError, 'changed'):
                s.apply()
            read.return_value = marked
            s.apply()
            self.assertNotIn(mark, run.call_args_list)
            self.record['boot'] = 'enrolled'
            read.side_effect = [self.table, marked]
            s.apply()
            self.assertEqual(run.call_args_list.count(mark), 1)
            read.side_effect = [self.table, self.table]
            with self.assertRaisesRegex(ValueError, 'readback'):
                s.apply()
