import io
import tarfile
import hashlib
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

sync = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/sync-mesa.py'))
recipe = b'''epoch=1
pkgver=26.3.2
pkgrel=2
arch=(x86_64)
build() {
    patch -Np1 < "../$src"
validpgpkeys=(
mesa-$_pkgver.tar.xz"{,.sig}
'''


class MesaSync(unittest.TestCase):
    def setUp(self):
        self.pin = dict(base_version='1:26.3.2-2', pkgbuild_sha256=hashlib.sha256(recipe).hexdigest(),
                        a8xx_runtime_unroll={}, a8xx_typed_ssbo={})

    def test_current(self):
        self.assertFalse(sync['update'](self.pin, 'a'*40, recipe))
        with self.assertRaises(ValueError):
            sync['update'](self.pin, 'a'*40, recipe+b'# change')

    def test_reject_old_or_changed_layout(self):
        for changed in [recipe.replace(b'pkgrel=2', b'pkgrel=1'),
                        recipe.replace(b'pkgrel=2', b'pkgrel=3').replace(b'build()', b'compile()'),
                        recipe.replace(b'26.3.2', b'27.0.0rc1')]:
            with self.assertRaises(ValueError):
                sync['update'](self.pin, 'a'*40, changed)

    @patch('subprocess.run')
    def test_numeric_revision_and_new_release(self, run):
        for data, base, rel in [(recipe.replace(b'pkgrel=2', b'pkgrel=10'), '1:26.3.2-10', '10'),
                                (recipe.replace(b'26.3.2', b'26.3.3').replace(b'pkgrel=2', b'pkgrel=1'),
                                 '1:26.3.3-1', '1')]:
            self.assertTrue(sync['update'](self.pin, 'a'*40, data))
            self.assertEqual(self.pin['base_version'], base)
            self.assertEqual(self.pin['a8xx_typed_ssbo']['test_pkgrel'], rel+'.3')
            self.assertEqual(self.pin['pkgbuild_sha256'], hashlib.sha256(data).hexdigest())

    def test_abi_only_rebuild(self):
        self.pin['a8xx_typed_ssbo']['test_pkgrel'] = '2.3'
        self.assertTrue(sync['refresh_abi'](self.pin, 4, False))
        self.assertEqual(self.pin['a8xx_typed_ssbo']['test_pkgrel'], '2.4')
        self.assertFalse(sync['refresh_abi'](self.pin, 4, False))
        self.assertEqual(self.pin['a8xx_typed_ssbo']['test_pkgrel'], '2.4')
        with self.assertRaises(ValueError):
            sync['refresh_abi'](self.pin, 3, False)
        self.assertTrue(sync['refresh_abi'](self.pin, 5, True))
        self.assertEqual(self.pin['a8xx_typed_ssbo']['test_pkgrel'], '2.4')

    def test_read_soname_from_alarm_database(self):
        def database(fields):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode='w:gz') as db:
                entry = tarfile.TarInfo('libdisplay-info-0.4.0-1/depends')
                entry.size = len(fields)
                db.addfile(entry, io.BytesIO(fields))
            buf.seek(0)
            return buf
        self.assertEqual(sync['display_info_abi'](database(
            b'%DEPENDS%\nglibc\n\n%PROVIDES%\nlibdisplay-info.so=4-64\n')), 4)
        for invalid in (b'%PROVIDES%\nlibdisplay-info.so=4-32\n',
                        b'%DEPENDS%\nlibdisplay-info.so=4-64\n',
                        b'%PROVIDES%\nlibdisplay-info.so=4-64\nlibdisplay-info.so=5-64\n'):
            with self.assertRaises(ValueError):
                sync['display_info_abi'](database(invalid))
