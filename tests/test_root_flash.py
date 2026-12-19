import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call

from installer import ext4_sparse as sparse, flash_rootfs as flash


class RootFlash(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.parts = folder / 'parts'
        source = folder / 'raw'
        with source.open('wb') as stream:
            stream.truncate(3 * sparse.WINDOW)
        self.identity = dict(size=source.stat().st_size, serial='test', guid='id', plan='hash')
        sparse.encode(source, self.parts, self.identity, full=True, limit=sparse.WINDOW)
        self.fb = Mock()
        self.variables = {'snapshot-update-status': 'none', 'current-slot': 'a',
                          'is-userspace': 'no', 'unlocked': 'yes',
                          'partition-size:linux_rootfs': hex(self.identity['size'])}
        self.fb.variable.side_effect = self.variables.__getitem__

    def test_unsafe_snapshot(self):
        for value in ('merging', 'snapshotted', 'unknown', '', None):
            self.variables['snapshot-update-status'] = value
            with self.assertRaisesRegex(ValueError, 'snapshot'):
                flash.flash(self.fb, self.parts, self.identity)
        self.fb.variable.side_effect = RuntimeError('missing')
        with self.assertRaises(RuntimeError):
            flash.flash(self.fb, self.parts, self.identity)
        self.fb.run.assert_not_called()
        self.fb.flash.assert_not_called()

    def test_all_parts_checked_before_erase(self):
        with self.assertRaises(ValueError):
            flash.flash(self.fb, self.parts, dict(self.identity, serial='other'))
        self.variables['partition-size:linux_rootfs'] = '0x1000'
        with self.assertRaises(ValueError):
            flash.flash(self.fb, self.parts, self.identity)
        self.variables['partition-size:linux_rootfs'] = hex(self.identity['size'])
        (self.parts / 'part-003.img').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            flash.flash(self.fb, self.parts, self.identity)
        self.fb.run.assert_not_called()

    def test_resume_only_retries_unconfirmed_parts(self):
        self.fb.flash.side_effect = [None, RuntimeError('offline'), None, None]
        with self.assertRaises(RuntimeError):
            flash.flash(self.fb, self.parts, self.identity)
        with self.assertRaises(ValueError):
            flash.flash(self.fb, self.parts, self.identity)
        flash.flash(self.fb, self.parts, self.identity, resume=True)
        self.fb.run.assert_called_once_with('erase', 'linux_rootfs')
        self.assertEqual(self.fb.flash.call_args_list, [
            call('linux_rootfs', self.parts / f'part-{n:03d}.img') for n in (1, 2, 2, 3)])
        with (self.parts / 'manifest.json').open('a') as stream:
            stream.write(' ')
        with self.assertRaisesRegex(ValueError, 'manifest'):
            flash.flash(self.fb, self.parts, self.identity, resume=True)
