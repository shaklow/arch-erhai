import base64
import json
from pathlib import Path
import struct
import zlib
import tempfile
import tomllib
import unittest
from unittest.mock import MagicMock, patch

from installer import unixnu_dual as dual


def guard(seq, linux=0):
    data = struct.pack('<4sII3xB44x', b'BGRD', 1, seq, linux)
    return data + struct.pack('<I', zlib.crc32(data))


def report(raw):
    return 'GUARD_B64=' + base64.b64encode(raw).decode()


class DualTests(unittest.TestCase):
    def test_menus(self):
        doc = tomllib.loads(dual.MENU.read_text())
        triple = tomllib.loads(dual.MENU.with_name('unixnu.toml').read_text())
        self.assertEqual(doc['boot']['default'], 'linux')
        self.assertEqual(triple['boot']['default'], 'macos')
        self.assertEqual(doc['driver'], triple['driver'])
        self.assertEqual(doc['entry'], [e for e in triple['entry'] if e['id'] != 'macos'])
        self.assertEqual([e['id'] for e in doc['entry']][:3], ['linux', 'linux-fallback', 'android'])
        self.assertNotIn('darwin', dual.MENU.read_text().lower())
        self.assertIn(dual.PIN, (dual.ROOT / 'packages/erhai-boot-switch/PKGBUILD').read_text())

    def test_single_menu(self):
        linux = tomllib.loads(dual.MENUS['linux'].read_text())
        both = tomllib.loads(dual.MENU.read_text())
        self.assertEqual(linux['boot'], dict(both['boot'], timeout=0))
        self.assertEqual(linux['driver'], both['driver'])
        self.assertEqual(linux['entry'], [e for e in both['entry'] if e['id'] != 'android'])

    def test_wrong_bundle_rejected_before_device_access(self):
        for mode in dual.MENUS:
            app = MagicMock()
            app.args.layout = mode
            app.manifest = dict(layout=next(m for m in dual.MENUS if m != mode), revision=dual.PIN)
            with self.assertRaisesRegex(ValueError, 'layout'):
                dual.transact(app, None, None)
            app.connect.assert_not_called()
            app.verify_files.assert_not_called()

    def test_prepare_rejects_ambiguous_allocation(self):
        import sys
        for options in ([], ['--layout', 'linux', 'prepare', '--android-gib', '96']):
            args = ['installer', '--upstream', '/tmp', '--bundle', '/tmp',
                    *(options or ['prepare']), '--serial', 'fixture', '--work', '/tmp/fake']
            with patch.object(sys, 'argv', args), patch.object(sys, 'stderr'), \
                    patch.object(dual, 'upstream') as repo, self.assertRaises(SystemExit) as error:
                dual.main()
            self.assertEqual(error.exception.code, 2)
            repo.assert_not_called()

    def test_guard_rejects_missing_incomplete_and_nonzero(self):
        for value in (b'', bytes(8), bytes(128), guard(1) + guard(2, 1),
                      guard(2, 1) + guard(1), bytes(64) + guard(1)[:-1] + b'X'):
            with self.assertRaises(ValueError):
                dual.check_trial(report(value))
        dual.check_trial(report(guard(0xffffffff, 1) + guard(0)))
        dual.check_trial(report(guard(2) + guard(1, 1)))

    def test_commit_needs_clean_guard_and_unchanged_target(self):
        with tempfile.TemporaryDirectory() as folder:
            app, api = MagicMock(), MagicMock()
            app.work = Path(folder)
            for name in ('boot-target.img', 'dual.json', 'installer.img'):
                (app.work / name).write_text(name)
            app.file.return_value = app.work / 'installer.img'
            app.table = 'planned'
            api.TRIPLET = ['boot_a']
            app.boot_info.return_value = {'boot_a': {'sha256': dual.sha(app.file())}}
            app.fb.variable.return_value = 'a'
            target = app.work / 'boot-target.img'
            (app.work / 'trial.json').write_text(json.dumps({
                'sha256': dual.sha(target), 'plan': dual.sha(app.work / 'dual.json')}))
            app.channel.run.return_value = report(guard(1, 1) + bytes(64))
            with self.assertRaises(ValueError):
                dual.finish(app, api, {}, 'planned')
            app.flash_verified_boot.assert_not_called()
            app.channel.run.return_value = report(guard(2) + guard(1, 1))
            dual.finish(app, api, {}, 'planned')
            app.flash_verified_boot.assert_called_once_with(target)
            target.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                dual.finish(app, api, {}, 'planned')
            self.assertEqual(app.flash_verified_boot.call_count, 1)

    def test_refuse_root_from_another_plan(self):
        with tempfile.NamedTemporaryFile() as root:
            part = dual.SimpleNamespace(size=0, guid='abc')
            with patch.object(dual, 'run'), patch.object(dual, 'capture', side_effect=[
                    'Fast link dest: ".erhai-unixnu/set-test"', 'root=PARTUUID=other rootfstype=ext4']):
                with self.assertRaisesRegex(ValueError, 'cmdline'):
                    dual.check_root(Path(root.name), part)

    def test_snapshot_blocks_trial_before_staging_or_device_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            app = MagicMock()
            app.work = Path(folder)
            (app.work / 'dual.json').write_text('{}')
            app.fb.variable.return_value = 'merging'
            with patch.object(dual, 'stage_root') as stage, self.assertRaisesRegex(ValueError, 'merging'):
                dual.trial(app, MagicMock(), MagicMock(), {}, object(), MagicMock())
            stage.assert_not_called()
            app.connect.assert_not_called()
            app.park_boot.assert_not_called()

    def test_resume_rechecks_gpt_and_never_repartitions(self):
        with tempfile.TemporaryDirectory() as folder:
            app, api, new = MagicMock(), MagicMock(), MagicMock()
            app.work = Path(folder)
            (app.work / 'dual.json').write_text('{}')
            (app.work / 'linux-root.parts').mkdir()
            (app.work / 'linux-root.parts/progress.json').write_text('{}')
            app.args.resume = True
            app.fb.variable.side_effect = lambda name: 'none' if name == 'snapshot-update-status' else 'a'
            app.file.return_value = app.work / 'dual.json'
            app.boot_info.return_value = {'boot_a': {'sha256': dual.sha(app.file.return_value)}}
            api.TRIPLET = ('boot_a',)
            with patch.object(dual.flash_rootfs, 'validate'), patch.object(dual.flash_rootfs, 'flash') as flash, \
                    patch.object(dual, 'start_trial') as start:
                with self.assertRaisesRegex(ValueError, 'Live GPT'):
                    dual.trial(app, api, None, {}, object(), new)
                flash.assert_not_called()
                app.table = new
                dual.trial(app, api, None, {}, object(), new)
                self.assertTrue(flash.call_args.args[-1])
                start.assert_called_once()
                app.park_boot.assert_not_called()
                app.fb.run.assert_not_called()
                app.fb.flash.assert_not_called()

    def test_interrupted_trial_never_flashes_permanent_boot(self):
        with tempfile.TemporaryDirectory() as folder:
            app, api, layout = MagicMock(), MagicMock(), MagicMock()
            app.work = Path(folder)
            app.table = old = object()
            app.boot_info.return_value = {'boot_a': 'stock'}
            app.args.resume = False
            (app.work / 'dual.json').write_text('{}')
            app.fb.variable.side_effect = lambda name: 'none' if name == 'snapshot-update-status' else 'a'
            layout.parse.return_value = old
            layout.commands.return_value = ['sgdisk', '/dev/sda']
            layout.CFG = {'disk': '/dev/sda'}
            api.logical_size.return_value = 42
            new = MagicMock()
            new.part.return_value.size = 42
            record = {'current': app.boot_info.return_value}
            app.channel.run.return_value = 'GPT verification failed'
            with patch.object(dual, 'stage_root'), self.assertRaisesRegex(ValueError, 'Invalid GPT'):
                dual.trial(app, api, layout, record, old, new)
            app.park_boot.assert_called_once()
            app.fb.flash.assert_not_called()
            app.flash_verified_boot.assert_not_called()
            self.assertFalse((app.work / 'trial.json').exists())

    def test_destructive_steps_require_separate_explicit_flags(self):
        import sys
        for action in ('trial', 'restore', 'commit'):
            args = ['dual', '--upstream', '/tmp', '--bundle', '/tmp', action,
                    '--serial', 'fixture', '--work', '/tmp/fake']
            if action == 'trial':
                args += ['--rootfs', '/tmp/root']
            with patch.object(sys, 'argv', args), patch.object(sys, 'stderr'), \
                    patch.object(dual, 'upstream') as repo, self.assertRaises(SystemExit) as error:
                dual.main()
            self.assertEqual(error.exception.code, 2)
            repo.assert_not_called()
