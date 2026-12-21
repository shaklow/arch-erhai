"""Fresh OPD2413 installation only. The initramfs pins every payload byte."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.request
import uuid

PLACEHOLDER = '22222222-3333-4444-8555-666666666666'
MANIFEST = Path('/opt/erhai/arch.json')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def fetch(manifest, dest, progress):
    total = sum(p['size'] for p in manifest['parts'])
    require(0 < total < 4 * 1024**3, 'Unexpected Arch download size')
    done = 0
    with dest.open('xb') as out:
        for i, part in enumerate(manifest['parts']):
            url = manifest['base'] + f'/root.zst.{i:02d}'
            digest = hashlib.sha256()
            remaining = part['size']
            with urllib.request.urlopen(url, timeout=120) as response:
                while data := response.read(1024**2):
                    remaining -= len(data)
                    require(remaining >= 0, 'Oversized Arch payload')
                    digest.update(data)
                    out.write(data)
                    done += len(data)
                    progress(done, total)
            require(not remaining and digest.hexdigest() == part['sha256'], f'Bad Arch chunk {i}')
    subprocess.run(['zstd', '-tq', dest], check=True)


def prepare(app, table):
    from layout import identify, validate
    require(app.mode == 'install' and not app.args.keep_android_linux and
            app.args.layout in ('linux-macos', 'android-linux-macos') and
            identify(table)['name'] == 'opd2413' and validate(table) == 'linux-macos' and
            [p.name for p in table.parts[15:]] == ['linux_rootfs', 'macos_esp', 'macos_nvram', 'macos'],
            'Automatic Arch install requires OPD2413 and a fresh unified layout')
    state = app.state
    manifest = MANIFEST.read_bytes()
    revision = hashlib.sha256(manifest).hexdigest()
    if app.resumed:
        require(state.get('arch_sha256') == revision, 'Resume with the original Arch installer')
    state['arch_sha256'] = revision
    if 'arch:linux_rootfs' in state['completed']:
        return
    require('boot:boot_a' not in state['completed'], 'Refusing late Arch installation')
    print('Downloading and checking Arch Linux before partition writes', flush=True)
    fetch(json.loads(manifest), app.work / 'arch.tar.zst',
          lambda done, total: app.events.transferred('arch', done, total))
    app.check_power()


def configure(root, guid):
    guid = str(uuid.UUID(guid))
    require(uuid.UUID(guid).int and guid != PLACEHOLDER, 'Invalid Arch PARTUUID')
    boot = (root / 'boot/erhai').resolve(strict=True)
    require(boot.is_relative_to(root / 'boot/.erhai-unixnu'), 'Unexpected boot directory')
    current = boot / 'current'
    for name in ('cmdline', 'sha256.json', 'vmlinuz', 'initrd.img', 'dtb'):
        path = current / name
        require(path.stat().st_size and path.samefile(boot / 'fallback' / name)
                and path.samefile(boot / 'linux-erhai' / name), 'Broken Arch boot links: ' + name)
    for path in (root / 'etc/erhai/kernel.cmdline', current / 'cmdline'):
        text = path.read_text()
        require(text.count('root=PARTUUID=' + PLACEHOLDER) == 1, 'Unexpected Arch cmdline')
        path.write_text(text.replace(PLACEHOLDER, guid))
    hashes = current / 'sha256.json'
    sums = json.loads(hashes.read_text())
    require(set(sums) == {'cmdline', 'vmlinuz', 'initrd.img', 'dtb'}, 'Unexpected boot file manifest')
    sums['cmdline'] = hashlib.sha256((current / 'cmdline').read_bytes()).hexdigest()
    for name, digest in sums.items():
        with (current / name).open('rb') as f:
            require(hashlib.file_digest(f, 'sha256').hexdigest() == digest, 'Corrupt Arch ' + name)
    hashes.write_text(json.dumps(sums) + '\n')


def extract(archive, root):
    subprocess.run(['tar', '--zstd', '--numeric-owner', '--xattrs', '--xattrs-include=*', '--acls',
                    '-xf', archive, '-C', root], check=True)


def deploy(app, table):
    from layout import parse
    part = table.part('linux_rootfs')
    archive = app.work / 'arch.tar.zst'
    require(app.mode == 'install' and not app.args.keep_android_linux and
            'erase:linux_rootfs' in app.state['completed'] and archive.is_file() and
            parse(app.channel.run('installer-device inspect')) == table,
            'Arch target changed or not freshly erased')
    device = app.fb.device(part.name)
    require(device == f'/dev/sda{part.number}' and Path(device).is_block_device() and
            int(app.fb.variable('partition-size:' + part.name), 16) == part.size and
            uuid.UUID(part.guid).int, 'Arch partition identity mismatch')
    app.check_power()
    print('Installing Arch Linux on ' + device, flush=True)
    app.channel.run('blockdev --setrw /dev/sda')
    subprocess.run(['mkfs.ext4', '-q', '-m', '0', '-E', 'nodiscard', '-L', 'arch-erhai', device], check=True)
    with tempfile.TemporaryDirectory(dir='/run') as temp:
        root = Path(temp)
        subprocess.run(['mount', '-t', 'ext4', device, root], check=True)
        try:
            extract(archive, root)
            configure(root, part.guid)
            os.sync()
        finally:
            subprocess.run(['umount', root], check=True)
    subprocess.run(['e2fsck', '-fn', device], check=True)
    archive.unlink()
