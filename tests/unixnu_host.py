"""Offline checks using the pinned upstream Python and ARM64 sources. Never opens a device."""
from pathlib import Path
import runpy
import struct
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from installer import unixnu_dual as dual


def table(layout, size):
    cfg = layout.CFG
    parts = [layout.Partition(p['number'], p['first'], p['last'], p['name'], p['type'],
                              str(uuid.uuid4()).upper()) for p in cfg['protected']]
    parts.append(layout.Partition(15, cfg['userdata_first_lba'], size - 6, 'userdata',
                                  layout.ANDROID, str(uuid.uuid4()).upper()))
    return layout.Table(size, size - 6, str(uuid.uuid4()).upper(), parts)


def report(stock):
    lines = [f'Disk /dev/sda: {stock.sectors} sectors', 'Sector size (logical/physical): 4096/4096',
             f'last usable sector is {stock.last}', f'Disk identifier (GUID): {stock.guid}']
    for p in stock.parts:
        lines.append(f'{p.number} {p.first} {p.last} 1 MiB 8300 {p.name}')
    for p in stock.parts:
        lines.extend([f'Partition GUID code: {p.kind}', f'Partition unique GUID: {p.guid}',
                      f'Attribute flags: {p.flags}', f"Partition name: '{p.name}'"])
    return '\n'.join(lines)


def layouts(layout):
    for size in layout.DISK_PRESETS.values():
        old = table(layout, size)
        new = dual.plan(layout, old, 96)
        assert old == layout.parse(report(old))
        assert new == layout.parse(report(new))
        assert old.parts[:14] == new.parts[:14]
        assert old.part('userdata').guid == new.part('userdata').guid
        assert [p.name for p in new.parts[15:]] == ['linux_rootfs', 'macos_esp', 'macos_nvram', 'linux_data']
        assert new.part('linux_rootfs').size == 60 * dual.GIB
        assert new.parts[-1].last == old.last
        assert '--delete=14' not in layout.commands(old, new)
        for unsafe, gib in ((old, 15), (old, 512), (new, 96)):
            try:
                dual.plan(layout, unsafe, gib)
            except ValueError:
                continue
            raise AssertionError('unexpected destructive plan')


def boot(repo, folder, api, layout):
    # Use the real Stage 0, shim and AVB tools with synthetic FD, EFI files and Android Image.
    dual.run('make', '-s', '-C', repo / 'boot/stage0', 'OUT=' + str(folder), 'CC=clang')
    (folder / 'erhai-esp.fd').write_bytes(bytes(0x2A8000))
    dual.make_shim(repo, folder)
    for name in dual.EFI:
        (folder / name).write_bytes(b'fixture')
    dual.make_esp(folder)
    hook = runpy.run_path(str(repo / 'tools/boot-hook.py'))
    hdr = bytearray(hook['V4_HEADER_BYTES'])
    hdr[:8] = b'ANDROID!'
    struct.pack_into('<I', hdr, 40, 4)
    struct.pack_into('<I', hdr, 20, len(hdr))
    kernel = bytearray(65536)
    kernel[56:60] = b'ARMd'
    struct.pack_into('<IQQ', kernel, 4, 0x1400000f, 0, len(kernel))
    stock = hook['write_android_v4'](hdr, kernel, b'')
    old = table(layout, layout.DISK_PRESETS[256])
    work = folder / 'private'
    work.mkdir()
    (folder / 'install.json').write_text('{}')
    app = MagicMock()
    app.args = SimpleNamespace(serial='fixture', android_gib=96, action='trial')
    app.work, app.bundle, app.table = work, folder, old
    app.boot_info.return_value = {'boot_a': {'bytes': 0x6000000}}
    app.fb.variable.return_value = 'a'
    app.file.side_effect = lambda role: folder / {
        'stage0': 'stage0.bin', 'uefi_esp': 'uefi.img', 'esp': 'esp.fat'}[role]

    def backup(info):
        path = work / 'backup'
        (path / 'android').mkdir(parents=True)
        (path / 'table.txt').write_text(report(old))
        (path / 'gpt.bin').write_bytes(b'gpt')
        for name in api.TRIPLET:
            (path / 'android' / (name + '.img')).write_bytes(stock)
        api.save_json(path / 'backup.json', dict(serial='fixture', table_sha256=dual.sha(path / 'table.txt'),
                      gpt_sha256=dual.sha(path / 'gpt.bin'), disk_guid=old.guid,
                      android={n: {'sha256': dual.sha(path / 'android' / (n + '.img'))} for n in api.TRIPLET}))

    app.backup.side_effect = backup
    dual.prepare(app, api, layout)
    app.fb.flash.assert_not_called()
    _, before, after = dual.load_plan(app, api, layout)
    assert old == before and api.validate(after) == 'android-linux'
    assert hook['read_android_v4']((work / 'boot-target.img').read_bytes())['kernel'] == kernel
    assert api.logical_size(work / 'esp.sparse') == dual.GIB
    with (work / 'esp.sparse').open('rb') as stream:
        stream.seek(28 + 12 + 28)
        assert int.from_bytes(stream.read(4), 'little') == after.part('macos_esp').first
    # An interrupted or modified trial must not prevent recovery from the original backup.
    (work / 'nvram.sparse').write_bytes(b'tampered')
    try:
        dual.load_plan(app, api, layout)
    except ValueError as e:
        assert 'nvram.sparse' in str(e)
    else:
        raise AssertionError('Accepted a modified image')
    app.args.action = 'restore'
    assert dual.load_plan(app, api, layout)[1:] == (before, after)


if __name__ == '__main__':
    repo = Path(sys.argv[1]).resolve()
    api, layout = dual.upstream(repo)
    layouts(layout)
    with tempfile.TemporaryDirectory() as temp:
        boot(repo, Path(temp), api, layout)
    print('Dual-system host checks passed')
