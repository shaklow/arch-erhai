"""Offline checks using the pinned upstream Python and ARM64 sources. Never opens a device."""
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from installer import unixnu_dual as dual


def table(layout, size):
    parts = [layout.Partition(p['number'], p['first'], p['last'], p['name'], p['type'],
                              str(uuid.uuid4()).upper()) for p in layout.protected('opd2413')]
    parts.append(layout.Partition(15, parts[-1].last + 1, size - 6, 'userdata',
                                  layout.ANDROID, str(uuid.uuid4()).upper()))
    return layout.Table(size, size - 6, str(uuid.uuid4()).upper(), parts)


def report(stock):
    lines = [f'Disk /dev/sda: {stock.sectors} sectors', 'Sector size (logical/physical): 4096/4096',
             f'last usable sector is {stock.last}', f'Disk identifier (GUID): {stock.guid}']
    for p in stock.parts:
        lines.append(f'{p.number} {p.first} {p.last} 1 MiB 8300 {p.name}')
    for p in stock.parts:
        lines.extend([f'Partition GUID code: {p.kind}', f'Partition unique GUID: {p.guid}',
                      f'First sector: {p.first}',
                      f'Attribute flags: {p.flags}', f"Partition name: '{p.name}'"])
    return '\n'.join(lines)


def layouts(layout):
    for size in layout.DISK_PRESETS.values():
        old = table(layout, size)
        single = dual.plan(layout, old, layout.CFG['android_gib'])
        new = dual.plan(layout, old, 96)
        assert single.parts[:14] == old.parts[:14]
        assert single.part('linux_rootfs').size == new.part('linux_rootfs').size + 80 * dual.GIB
        assert single == layout.parse(report(single))
        assert old == layout.parse(report(old))
        assert new == layout.parse(report(new))
        assert old.parts[:14] == new.parts[:14]
        assert old.part('userdata').guid == new.part('userdata').guid
        assert [p.name for p in new.parts[15:]] == ['macos_esp', 'macos_nvram', 'linux_rootfs']
        assert new.part('linux_rootfs').size > 68 * dual.GIB
        assert new.parts[-1].last == old.last
        assert '--delete=14' not in layout.commands(old, new)
        for unsafe, gib in ((old, 15), (old, 512), (new, 96)):
            try:
                dual.plan(layout, unsafe, gib)
            except ValueError:
                continue
            raise AssertionError('unexpected destructive plan')


def boot(repo, folder, api, layout, mode):
    # Use the real Stage 0, shim and AVB tools with synthetic FD, EFI files and Android Image.
    dual.run('make', '-s', '-C', repo / 'boot/stage0', 'OUT=' + str(folder), 'CC=clang')
    (folder / 'erhai-esp.fd').write_bytes(bytes(0x2A8000))
    dual.make_shim(repo, folder)
    for name in dual.EFI:
        (folder / name).write_bytes(b'fixture')
    dual.make_esp(folder, mode)
    assert subprocess.check_output(['mtype', '-i', folder / 'esp.fat',
                                    '::/EFI/UniXNU/unixnu.toml']) == dual.MENUS[mode].read_bytes()
    hook = runpy.run_path(str(repo / 'tools/boot-hook.py'))
    hdr = bytearray(hook['V4_HEADER_BYTES'])
    hdr[:8] = b'ANDROID!'
    struct.pack_into('<I', hdr, 40, 4)
    struct.pack_into('<I', hdr, 20, len(hdr))
    kernel = bytearray(65536)
    kernel[56:60] = b'ARMd'
    struct.pack_into('<IQQ', kernel, 4, 0x1400000f, 0, len(kernel))
    stock = hook['write_android_v4'](hdr, kernel, b'')
    if mode == 'linux':
        dtb = subprocess.check_output(['dtc', '-I', 'dts', '-O', 'dtb'], input=b"""/dts-v1/;
            / { #address-cells=<2>; #size-cells=<2>;
                reserved-memory { #address-cells=<2>; #size-cells=<2>; ranges; }; };""")
        ram = hook['write_v2_boot'](kernel, b'ramdisk', dtb, b'erhai.installer=1', 0,
                                    (0x8000, 0x1000000, 0x100, 0x1F00000))
        hook['seal_boot_image'](ram, 0x6000000, None, api.AVBTOOL, folder / 'installer.img')
    old = table(layout, layout.DISK_PRESETS[256])
    work = folder / 'private'
    (folder / 'install.json').write_text('{}')
    app = MagicMock()
    app.manifest = dict(layout=mode, revision=dual.PIN)
    app.args = SimpleNamespace(serial='fixture', android_gib=96 if mode != 'linux' else None,
                               action='prepare', layout=mode, work=work)
    app.work, app.bundle, app.table = work, folder, old
    app.boot_info.return_value = {'boot_a': {'bytes': 0x6000000}}
    app.fb.variable.side_effect = lambda name: 'none' if name == 'snapshot-update-status' else 'a'
    app.file.side_effect = lambda role: folder / {
        'stage0': 'stage0.bin', 'uefi_esp': 'uefi.img', 'esp': 'esp.fat', 'installer': 'installer.img'}[role]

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
    dual.transact(app, api, layout)
    app.args.action = 'trial'
    app.fb.flash.assert_not_called()
    _, before, after = dual.load_plan(app, api, layout)
    assert old == before and api.validate(after) == mode
    target = (work / 'boot-target.img').read_bytes()
    assert hook['parse_avb_footer'](target)
    if mode == 'linux':
        assert after.part('userdata').size == 16 * dual.GIB
        assert (work / 'abl.dtb').read_bytes() == dtb
        assert b'cont_splash_region' in hook['read_v2_boot'](target)['dtb']
        assert hook['inspect_hooked_boot'](target)['have_android'] == 0
    else:
        assert hook['read_android_v4'](target)['kernel'] == kernel
    assert api.logical_size(work / 'esp.sparse') == dual.GIB
    with (work / 'esp.sparse').open('rb') as stream:
        stream.seek(28 + 12 + 28)
        assert int.from_bytes(stream.read(4), 'little') == after.part('macos_esp').first
    plan_path = work / 'dual.json'
    state = dual.json.loads(plan_path.read_text())
    split = dual.plan(layout, old, state['android_gib'], legacy_restore=True)
    plan_path.write_text(dual.json.dumps(dict(state, table=dual.asdict(split))))
    try:
        dual.load_plan(app, api, layout)
    except ValueError as e:
        assert 'obsolete layout' in str(e)
    else:
        raise AssertionError('Accepted split layout for a new trial')
    app.args.action = 'restore'
    assert dual.load_plan(app, api, layout)[1:] == (before, split)
    plan_path.write_text(dual.json.dumps(state))
    app.args.action = 'trial'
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
    for mode in dual.MENUS:
        with tempfile.TemporaryDirectory() as temp:
            boot(repo, Path(temp), api, layout, mode)
    print('Dual and Linux-only host checks passed')
