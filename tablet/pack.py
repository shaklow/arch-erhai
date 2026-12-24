"""Reassemble the pinned Android v2 installer with a verified Arch overlay."""
import hashlib
import json
import lzma
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def overlay(source):
    # The optional tablet-only stage is absent from host bundles.
    for old, new in [
        ("        actions = [('partition', 'table', 'gpt')] if cmd else []",
         """        auto_arch = not keep and 'linux' in LAYOUT_SYSTEMS[self.args.layout]
        if auto_arch:
            import arch_payload
            arch_payload.prepare(self, new)
        actions = [('partition', 'table', 'gpt')] if cmd else []"""),
        ("        actions += [('partition', 'flash', 'macos_nvram')",
         """        if auto_arch:
            actions.append(('partition', 'arch', 'linux_rootfs'))
        actions += [('partition', 'flash', 'macos_nvram')"""),
        ('            flash=lambda name: self.flash_nvram(new),',
         '''            arch=lambda name: arch_payload.deploy(self, new),
            flash=lambda name: self.flash_nvram(new),''')]:
        if source.count(old) != 1:
            raise ValueError('Review tablet installer overlay: ' + old)
        source = source.replace(old, new)
    compile(source, 'tablet.py', 'exec')
    return source


def replace_newc(data, changes, additions):
    output = bytearray()
    pos = 0
    while True:
        header = bytearray(data[pos:pos+110])
        if header[:6] != b'070701':
            raise ValueError('Invalid initramfs')
        size, length = int(header[54:62], 16), int(header[94:102], 16)
        name = data[pos+110:pos+109+length].decode()
        start = (pos+110+length+3) & ~3
        body = data[start:start+size]
        pos = (start+size+3) & ~3
        if name == 'TRAILER!!!':
            if changes:
                raise ValueError('Missing initramfs targets: ' + str(changes.keys()))
            for ino, (path, content) in enumerate(additions.items(), 1000000):
                name_bytes = path.encode() + bytes(1)
                fields = [ino, 0o100644, 0, 0, 1, 0, len(content), 0, 0, 0, 0, len(name_bytes), 0]
                output.extend(b'070701' + b''.join(f'{v:08x}'.encode() for v in fields) + name_bytes)
                output.extend(bytes(-len(output) % 4))
                output.extend(content)
                output.extend(bytes(-len(output) % 4))
            output.extend(header + b'TRAILER!!!\0' + bytes(3))
            return output
        if name in changes:
            body = changes.pop(name)(body)
        header[54:62] = f'{len(body):08x}'.encode()
        output.extend(header + name.encode() + b'\0')
        output.extend(bytes(-len(output) % 4))
        output.extend(body)
        output.extend(bytes(-len(output) % 4))


def build(up, stock, ui, payload, dest, tag):
    subprocess.run(['sha256sum', '-c', HERE/'upstream.sha256'], cwd=stock, check=True)
    subprocess.run(['sha256sum', '-c', 'SHA256SUMS'], cwd=payload, check=True)
    dest.mkdir()
    base = 'https://github.com/shaklow/arch-erhai/releases/download/' + tag
    parts = []
    for i, part in enumerate(sorted(payload.glob('root.zst.*'))):
        if part.name != f'root.zst.{i:02d}':
            raise ValueError('Unexpected chunk order')
        parts.append(dict(size=part.stat().st_size, sha256=sha(part)))
        shutil.copyfile(part, dest/part.name)
    if not parts:
        raise ValueError('No Arch payload')
    for path in stock.glob('erhai-prebuilt-*.tar.zst'):
        shutil.copyfile(path, dest/path.name)
    boot = dest/'erhai-prebuilt-boot.tar.zst'
    stage = dest.parent/'staged-boot'
    stage.mkdir()
    subprocess.run(['tar', '--zstd', '-xf', boot, '-C', stage], check=True)
    shutil.copyfile(ui/'UniXNU.efi', stage/'UniXNU.efi')
    subprocess.run(['tar', '--sort=name', '--owner=0', '--group=0', '--mtime=@0', '--zstd', '-cf',
                    boot, '-C', stage, *sorted(p.name for p in stage.iterdir())], check=True)
    sums = ''.join(f'{sha(p)}  {p.name}\n' for p in sorted(dest.glob('erhai-prebuilt-*')))
    segment = runpy.run_path(str(up/'boot/installer/erhai-self-image'))['segments']
    hook = runpy.run_path(str(up/'tools/boot-hook.py'))
    image = (stock/'installer.img').read_bytes()
    kernel, ramdisk, dtb, cmd = segment(image)
    src = up/'tools/installer'
    prefix = 'opt/erhai/src/tools/installer/'
    def update(**kw):
        return lambda body: json.dumps(dict(json.loads(body), **kw)).encode()
    additions = {prefix+'arch_payload.py': (HERE/'arch_payload.py').read_bytes(),
                 'opt/erhai/arch.json': json.dumps(dict(base=base, parts=parts)).encode()}
    source = overlay((src/'tablet.py').read_text())
    changes = {
        'opt/erhai/release.json': update(assets=base),
        'etc/erhai-installer.json': update(url=base+'/installer.img'),
        'opt/erhai/prebuilt.sha256': lambda _: sums.encode(),
        'opt/erhai/ui/erhai-installer-ui': lambda _: (ui/'erhai-installer-ui').read_bytes(),
        prefix+'tablet.py': lambda _: source.encode(),
    }
    server_src = (src/'setup_server.py').read_text()
    old_xfer = "        self.progress.update(name, done, total)"
    if server_src.count(old_xfer) != 1:
        raise ValueError('Review tablet setup_server progress overlay: ' + old_xfer)
    server = server_src.replace(
        old_xfer,
        "        self.progress.update('check' if name == 'arch' else name, done, total)",
        1,
    )
    compile(server, 'setup_server.py', 'exec')
    changes[prefix+'setup_server.py'] = lambda _: server.encode()
    for name in ('layout.py', 'main.py'):
        changes[prefix+name] = lambda _, name=name: (src/name).read_bytes()
    raw = replace_newc(lzma.decompress(ramdisk), changes, additions)
    ram = lzma.compress(raw, check=lzma.CHECK_CRC32, preset=7)
    cmd = re.sub(rb'erhai.initrd_sha256=[0-9a-f]{64}', b'erhai.initrd_sha256='+hashlib.sha256(ram).hexdigest().encode(), cmd)
    addresses = tuple(struct.unpack_from('<I', image, off)[0] for off in (12,20,32,1652))
    version = struct.unpack_from('<I', image, 44)[0]
    if hashlib.sha256(ram).hexdigest().encode() not in cmd:
        raise ValueError('Missing initrd digest')
    body = hook['write_v2_boot'](kernel, ram, dtb, cmd, version, addresses)
    target = dest/'installer.img'
    hook['seal_boot_image'](body, len(image), None, up/'tools/build-support/avbtool.py', target)
    if segment(target.read_bytes()) != (kernel, ram, dtb, cmd) or target.stat().st_size != len(image):
        raise ValueError('Installer image verification failed')
    (dest/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(dest.iterdir())))


if __name__ == '__main__':
    build(*(Path(p).resolve() for p in sys.argv[1:6]), sys.argv[6])
