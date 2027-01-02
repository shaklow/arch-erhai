"""Read back the generated installer and verify the downloads it will request."""
import gzip
import hashlib
import json
import lzma
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from pack import sha

up, dist = map(Path, sys.argv[1:3])
base = 'https://github.com/shaklow/arch-erhai/releases/download/' + sys.argv[3]
segments = runpy.run_path(str(up/'boot/installer/erhai-self-image'))['segments']
kernel, ram, dtb, cmd = segments((dist/'installer.img').read_bytes())
assert b'erhai.initrd_sha256=' + hashlib.sha256(ram).hexdigest().encode() in cmd
with tempfile.TemporaryDirectory() as work:
    subprocess.run(['cpio','-idm','--no-absolute-filenames','--no-preserve-owner'], cwd=work,
                   input=lzma.decompress(ram), check=True)
    root = Path(work)
    meta = json.loads((root/'etc/erhai-installer.json').read_text())
    assert meta['url'] == base+'/installer.img'
    assert meta['kernel_sha256'] == hashlib.sha256(gzip.decompress(kernel)).hexdigest()
    assert meta['dtb_sha256'] == hashlib.sha256(dtb).hexdigest()
    app = root/'opt/erhai'
    assert json.loads((app/'release.json').read_text())['assets'] == base
    manifest = json.loads((app/'arch.json').read_text())
    assert manifest['base'] == base
    for i, part in enumerate(manifest['parts']):
        path = dist/f'root.zst.{i:02d}'
        assert part == dict(size=path.stat().st_size, sha256=sha(path))
    subprocess.run(['sha256sum','-c',(app/'prebuilt.sha256').resolve()], cwd=dist, check=True)
    src = app/'src/tools/installer'
    for name in ('tablet','arch_payload','layout','main','setup_server'):
        compile((src/(name+'.py')).read_text(), name, 'exec')
    assert b'arch_payload.deploy' in (src/'tablet.py').read_bytes()
    assert (app/'ui/erhai-installer-ui').read_bytes()[:4] == b'\x7fELF'
    efi = subprocess.check_output(['tar','--zstd','-xOf',dist/'erhai-prebuilt-boot.tar.zst','UniXNU.efi'])
    assert efi.startswith(b'MZ') and efi == Path('ui/UniXNU.efi').read_bytes()
    subprocess.run(['sha256sum','-c','PREBUILT-SHA256SUMS'], cwd=dist, check=True)
    prebuilt = json.loads((dist/'prebuilt-manifest.json').read_text())
    for entry in prebuilt['archives'].values():
        archive = dist/entry['filename']
        assert entry['bytes'] == archive.stat().st_size
        assert entry['sha256'] == sha(archive)
    updater = subprocess.check_output(
        ['tar','--zstd','-xOf',dist/'erhai-prebuilt-userland.tar.zst','utilities/install/usr/local/bin/erhai-update'],
        text=True,
    )
    assert 'shaklow/arch-erhai' in updater and 'yzddmr6/onepluspad-2pro-macos' not in updater
    subprocess.run(['sh','-n'], input=updater, text=True, check=True)
