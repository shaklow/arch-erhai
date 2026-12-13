import base64
import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import MagicMock, patch

from installer import unixnu_dual as dual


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

    def test_guard_rejects_missing_incomplete_and_nonzero(self):
        for value in (b'', bytes(7), bytes(6) + b'\x01\xfe', bytes(7) + b'\xff'):
            with self.assertRaises(ValueError):
                dual.check_trial('SDAM_B64=' + base64.b64encode(value).decode())
        dual.check_trial('SDAM_B64=AAAAAAAAAAA=\nCONSOLE\n')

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
            app.channel.run.return_value = 'SDAM_B64=AAAAAAAAAf4='
            with self.assertRaises(ValueError):
                dual.finish(app, api, {}, 'planned')
            app.flash_verified_boot.assert_not_called()
            app.channel.run.return_value = 'SDAM_B64=AAAAAAAAAAA='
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
