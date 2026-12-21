"""Run simulated tablet transactions with the release overlay, no block device."""
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
import arch_payload
import pack

up = Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(up/'tests/installer'))
import test_tablet as test

backend = up/'tools/installer/tablet.py'
exec(compile(pack.overlay(backend.read_text()), str(backend), 'exec'), vars(test.tablet))


class Flows(test.TabletFlows):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(arch_payload, 'MANIFEST', Path(__file__).with_name('test-manifest.json')))
        self.enterContext(patch.object(arch_payload, 'fetch'))
        self.write = self.enterContext(patch.object(arch_payload, 'deploy'))

    def test_auto(self):
        for layout in ('linux-macos', 'android-linux-macos'):
            self.write.reset_mock()
            t, app = self.install(layout, self.tablet(name=layout))
            self.write.assert_called_once()
            self.assertIn('arch:linux_rootfs', app.state['completed'])
            self.assertLess(app.state['completed'].index('arch:linux_rootfs'),
                            app.state['completed'].index('boot:boot_a'))
            self.write.reset_mock()
            self.run_installer(self.installer(t, 'reinstall-macos', layout))
            self.write.assert_not_called()

    def test_failure(self):
        t = self.tablet()
        self.write.side_effect = ValueError('failed extraction')
        with self.assertRaisesRegex(ValueError, 'failed extraction'):
            self.install('linux-macos', t)
        self.assertEqual(self.boot_a(t), self.android_boot)
        self.write.side_effect = None
        self.run_installer(self.installer(t, 'install', 'linux-macos', run=1))
        self.assertEqual(self.write.call_count, 2)

    def test_download(self):
        t = self.tablet()
        arch_payload.fetch.side_effect = ValueError('hash mismatch')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            self.install('linux-macos', t)
        self.assertFalse(self.tablet_writes(t))


suite = unittest.TestSuite(Flows(name) for name in ('test_auto', 'test_failure','test_download'))
sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
