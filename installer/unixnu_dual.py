#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Private Arch provisioning with optional Android for OPD2413 with pinned UniXNU."""
import argparse
import base64
from dataclasses import asdict, replace
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
from types import SimpleNamespace
import uuid
import zlib

if __package__:
    from . import ext4_sparse, flash_rootfs
else:
    import ext4_sparse
    import flash_rootfs

ROOT = Path(__file__).resolve().parents[1]
PIN = json.loads((ROOT / 'sources.lock').read_text())['unixnu']['commit']
MENU = ROOT / 'boot/unixnu/unixnu-dual.toml'
MENUS = {'android-linux': MENU, 'linux': MENU.with_name('unixnu-linux.toml')}
EFI = ('UniXNU.efi', 'Ext4Dxe.efi')
GIB = 1 << 30


def need(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args):
    subprocess.run(args, check=True)


def capture(*args):
    return subprocess.check_output(args, text=True).strip()


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def upstream(repo):
    need(capture('git', '-C', repo, 'rev-parse', 'HEAD') == PIN, 'Wrong UniXNU revision')
    need(not capture('git', '-C', repo, 'status', '--porcelain', '--untracked-files=all'),
         'Use a clean, dedicated upstream checkout')
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(repo / 'tools/installer'))
    import main
    import layout
    return main, layout


def plan(layout, stock, android_gib, *, legacy_restore=False):
    """Keep the protected prefix and userdata identity. Last partition takes the remainder."""
    need(stock.sectors in layout.DISK_PRESETS.values(), 'Unrecognized 256/512 GB disk size')
    need(layout.validate(stock) == 'stock', 'Fresh installation requires a stock GPT')
    need(layout.identify(stock)['name'] == 'opd2413', 'Arch requires the OPD2413 partition layout')
    cfg = layout.CFG
    need(android_gib >= cfg['android_gib'], 'Android userdata allocation too small')
    sectors = GIB // layout.SECTOR
    user = stock.part('userdata')
    parts = stock.parts[:14] + [replace(user, last=user.first + android_gib * sectors - 1)]
    first = layout.align(parts[-1].last + 1)
    boot = [(layout.ESP_NAME, sectors),
            (layout.NVRAM_NAME, cfg['macos_nvram_mib'] * layout.MIB // layout.SECTOR)]
    minimum = cfg['linux_root_gib'] * sectors
    volumes = [*boot, ('linux_rootfs', None)]
    if legacy_restore:
        volumes = [('linux_rootfs', minimum), *boot, ('linux_data', None)]
    for name, count in volumes:
        last = stock.last if count is None else first + count - 1
        need(first == layout.align(first) and last <= stock.last, 'Insufficient space for ' + name)
        if count is None:
            need(last - first + 1 >= 8 * sectors + (0 if legacy_restore else minimum),
                 'Insufficient Linux space')
        parts.append(layout.Partition(len(parts) + 1, first, last, name, layout.TYPES[name],
                                      str(uuid.uuid4()).upper()))
        first = last + 1
    return replace(stock, parts=parts)


def make_shim(repo, folder):
    # Same shim as boot-build-kc.py in ESP mode, with no appended XNU payload.
    config = tomllib.loads((repo / 'boards/erhai/board.toml').read_text())['boot']['firmware']
    fd = (folder / 'erhai-esp.fd').read_bytes()
    need(len(fd) == config['size'], 'Unexpected UEFI FD size')
    watchdog = SimpleNamespace(ramoops_base=config['ramoops_base'], bark=30000,
                               bite=32000, sequence='bark,bite,control,ping')
    tools = runpy.run_path(str(repo / 'tools/boot-build-diagnostics.py'))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        prefix = tools['shim'](Path(tmp), len(fd), config, watchdog, main=repo / 'boot/darwin/shim.c')
    shim = bytes(prefix) + fd
    hook = runpy.run_path(str(repo / 'tools/boot-hook.py'))
    need(hook['inspect_arm64_kernel'](shim)[2] == len(shim), 'Invalid BootShim size')
    (folder / 'uefi.img').write_bytes(shim)


def make_esp(folder, mode):
    image = folder / 'esp.fat'
    run('mformat', '-i', image, '-C', '-F', '-S', '5', '-M', '4096', '-T', str(GIB // 4096),
        '-h', '1', '-s', '1', '-c', '1', '-H', '0', '-v', 'MACOS_ESP', '::')
    for directory in ('::/EFI', '::/EFI/UniXNU'):
        run('mmd', '-i', image, directory)
    for src, name in [(folder / name, name) for name in EFI] + [(MENUS[mode], 'unixnu.toml')]:
        dest = '::/EFI/UniXNU/' + name
        run('mcopy', '-i', image, src, dest)
        need(subprocess.check_output(['mtype', '-i', image, dest]) == src.read_bytes(),
             'ESP readback failed for ' + name)


def build(args, api):
    repo, folder = args.upstream, args.bundle
    need(not folder.is_relative_to(ROOT) and not folder.is_relative_to(repo),
         'Keep the private bundle outside both repositories')
    with args.installer.open('rb') as stream:
        head = stream.read(4096)
        stream.seek(-64, os.SEEK_END)
        need(head.startswith(b'ANDROID!') and b'erhai.installer=1' in head and stream.read(4) == b'AVBf',
             'Expected upstream sealed RAM installer')
    folder.mkdir(mode=0o700)
    shutil.copyfile(args.installer, folder / 'installer.img')
    # Keep installer and recovery inputs clean. Build the same picker used by
    # the triple-boot bundle in a private clone, without changing its GPT code.
    with tempfile.TemporaryDirectory(dir=folder.parent) as scratch:
        staged = Path(scratch) / "macos"
        run("git", "clone", "--local", "--no-hardlinks", "--quiet", repo, staged)
        run(sys.executable, ROOT / "scripts/stage-series.py", staged)
        for target, extra in [('stage0', []), ('firmware', ['--esp'])]:
            run(sys.executable, staged / 'tools/build', target, '--inputs', args.inputs.resolve(),
                '--output', folder, *extra)
    make_shim(repo, folder)
    make_esp(folder, args.layout)
    files = {'installer': 'installer.img', 'stage0': 'stage0.bin', 'uefi_esp': 'uefi.img', 'esp': 'esp.fat'}
    api.save_json(folder / 'install.json', dict(
        layout=args.layout, revision=PIN,
        files={role: dict(name=name, bytes=(folder / name).stat().st_size, sha256=sha(folder / name))
               for role, name in files.items()}))


def check_root(image, part):
    need(image.is_file() and image.stat().st_size <= part.size, 'Image exceeds root partition')
    run('e2fsck', '-fn', image)
    link = capture("debugfs", "-R", "stat /boot/erhai", image)
    pointer = re.search(r'Fast link dest: "(\.erhai-unixnu/set-[-a-z0-9_]+)"', link)
    need(pointer, "Missing Arch boot link")
    for slot in ('current', 'fallback'):
        path = "/boot/" + pointer[1] + "/" + slot
        line = capture('debugfs', '-R', 'cat ' + path + '/cmdline', image)
        roots = [word for word in line.split() if word.startswith('root=')]
        need(roots == ['root=PARTUUID=' + part.guid.lower()] and 'rootfstype=ext4' in line.split(),
             'Arch cmdline does not match this plan')
        for item in ('dtb', 'vmlinuz', 'initrd.img'):
            stat = capture('debugfs', '-R', 'stat ' + path + '/' + item, image)
            need('Type: regular' in stat and re.search(r'\bSize:\s+[1-9]', stat), 'Missing ' + item)


def expand_ext4(image, target, size):
    """Grow an offline sparse copy only. Keep the original for a retry."""
    need(size >= image.stat().st_size and size % 4096 == 0, 'Invalid ext4 target size')
    need(not target.exists() and not target.is_symlink(), 'Choose a fresh ext4 output')
    run('cp', '--sparse=always', '--reflink=auto', '--', image, target)
    with target.open('r+b') as stream:
        stream.truncate(size)
    run('e2fsck', '-fp', target)
    run('resize2fs', target)
    run('e2fsck', '-fn', target)
    header = capture('dumpe2fs', '-h', target)

    def field(name):
        value = re.search('^' + name + r':\s+(\d+)$', header, re.M)
        need(value, 'Missing ext4 field ' + name)
        return int(value[1])

    # resize2fs may omit a partial final block group too small for its metadata.
    capacity = field('Block count') * field('Block size')
    need(0 <= size - capacity < field('Blocks per group') * field('Block size'),
         'Unexpected ext4 capacity')
    need(target.stat().st_size == size, 'Unexpected raw image length')


def stage_root(image, part, sparse, identity, full=False):
    need(not sparse.exists() and not sparse.is_symlink(), 'Choose a new sparse output path')
    need(image.is_file() and image.stat().st_size == 60 * GIB, 'Expected raw 60 GiB Arch image')
    check_root(image, part)
    with tempfile.TemporaryDirectory(dir=sparse.parent) as tmp:
        grown = Path(tmp) / 'root.ext4'
        expand_ext4(image, grown, part.size)
        ext4_sparse.encode(grown, sparse, identity, full)
    flash_rootfs.validate(sparse, identity)


def check_trial(report):
    # v0.14 stores two alternating BGRD records in macos_nvram. An empty
    # partition cannot prove that Arch acknowledged the trial.
    value = re.search(r'^GUARD_B64=(\S+)$', report, re.M)
    raw = base64.b64decode(value[1], validate=True) if value else b''
    need(len(raw) == 128, 'Missing or incomplete boot guard report')
    newest = None
    for record in (raw[:64], raw[64:]):
        magic, version, seq = struct.unpack_from('<4sII', record)
        if magic != b'BGRD' or version != 1 or zlib.crc32(record[:60]) != int.from_bytes(record[60:], 'little'):
            continue
        if newest is None or 0 < (seq - newest[0]) % 2**32 < 2**31:
            newest = seq, record[12:16]
    need(newest is not None and newest[1] == bytes(4),
         'Arch has not cleared the boot guard. Do not commit boot_a.')


def to_fastboot(app):
    app.channel.reboot_bootloader()
    need(app.fb.variable('current-slot') == 'a', 'Active slot changed')


def verify_backup(app, record):
    backup = app.work / 'backup'
    need(record['serial'] == app.args.serial and record['table_sha256'] == sha(backup / 'table.txt')
         and record['gpt_sha256'] == sha(backup / 'gpt.bin'), 'Backup mismatch')
    need(set(record['android']) == {'boot_a', 'init_boot_a', 'vendor_boot_a'}, 'Incomplete backup')
    for name, info in record['android'].items():
        need(sha(backup / 'android' / (name + '.img')) == info['sha256'], 'Invalid Android backup')


def prepare(app, api, layout):
    app.connect()
    app.check_memory()
    table = plan(layout, app.table, app.args.android_gib)
    api.show(table)
    info = app.boot_info()
    app.backup(info)
    target = app.work / 'boot-target.img'
    hook = runpy.run_path(str(api.HOOK_TOOL))
    inputs = dict(stage0_path=app.file('stage0'), uefi_path=app.file('uefi_esp'))
    standalone = app.args.layout == 'linux'
    if standalone:
        # Keep a usable Android recovery source even though Stage 0 won't embed it.
        stock = hook['read_android_v4']((app.work / 'backup/android/boot_a.img').read_bytes())
        need(stock['kernel'], 'Missing Android recovery kernel')
        # The sealed RAM installer carries upstream's ABL handoff DTB.
        # The Arch kernel still loads its own matching DTB from ext4.
        data = app.file('installer').read_bytes()
        footer = hook['parse_avb_footer'](data)
        need(footer, 'Missing installer AVB footer')
        ram = hook['read_v2_boot'](data[:footer['original_size']])
        need(ram and ram['dtb'], 'Expected a v2 RAM installer with an ABL DTB')
        dtb = app.work / 'abl.dtb'
        dtb.write_bytes(ram['dtb'])
        options = dict(no_android=True, dtb_path=dtb)
    else:
        options = dict(android_path=app.work / 'backup/android/boot_a.img')
    hook['hook_boot_image'](output_path=target, **options, **inputs)
    boot_data = target.read_bytes()
    meta = hook['inspect_hooked_boot'](boot_data)
    need(meta and meta['have_android'] == int(not standalone), 'Wrong Stage 0 Android mode')
    if standalone:
        board = hook['load_board_config'](hook['DEFAULT_BOARD'], None)
        avb = hook['parse_avb_footer'](boot_data)
        uefi = hook['read_uefi_input'](hook['read_regular'](inputs['uefi_path'], board['boot_bytes']))
        uefi['dtb'] = hook['read_regular'](dtb, board['dtb_window'])
        expected = hook['compose_payload'](
            None, hook['read_regular'](inputs['stage0_path'], hook['STAGE0_LIMIT']),
            uefi, board, hook['DEFAULT_BOARD'])
        ok = avb is not None and boot_data[:avb['original_size']] == expected
    else:
        ok = hook['is_hooked_with'](boot_data, **inputs)
    need(ok and target.stat().st_size == info['boot_a']['bytes'], 'Stage 0 boot image verification failed')
    api.encode(app.file('esp'), app.work / 'esp.sparse', table.part(layout.ESP_NAME).first)
    api.zero_image(app.work / 'nvram.sparse', table.part(layout.NVRAM_NAME).size)
    api.save_json(app.work / 'dual.json', dict(
        layout=app.args.layout, android_gib=app.args.android_gib, table=asdict(table), bundle=sha(app.bundle / 'install.json'),
        hashes={name: sha(app.work / name) for name in ('boot-target.img', 'esp.sparse', 'nvram.sparse')}))
    to_fastboot(app)
    print('linux_rootfs PARTUUID=' + table.part('linux_rootfs').guid.lower())


def load_plan(app, api, layout):
    work = app.work
    record = json.loads((work / 'backup/backup.json').read_text())
    verify_backup(app, record)
    state = json.loads((work / 'dual.json').read_text())
    need(state.get('layout', 'android-linux') == app.args.layout, 'Saved layout mismatch')
    if app.args.layout == 'linux':
        need(state['android_gib'] == layout.CFG['android_gib'], 'Changed userdata reservation')
    need(state['bundle'] == sha(app.bundle / 'install.json'), 'Bundle changed')
    if app.args.action != 'restore':
        for name in ('boot-target.img', 'esp.sparse', 'nvram.sparse'):
            need(sha(work / name) == state['hashes'][name], 'Changed ' + name)
    old = layout.parse((work / 'backup/table.txt').read_text())
    legacy = app.args.action == 'restore' and len(state['table']['parts']) == 19
    new = plan(layout, old, state['android_gib'], legacy_restore=legacy)
    need(old.guid == record['disk_guid'] and len(state['table']['parts']) == len(new.parts),
         'Wrong saved disk or obsolete layout')
    for i, saved in enumerate(state["table"]["parts"][15:], 15):
        new.parts[i] = replace(new.parts[i], guid=str(uuid.UUID(saved["guid"])).upper())
    need(asdict(new) == state['table'] and len({p.guid for p in new.parts}) == len(new.parts),
         'Partition plan changed')
    # The stock validator does not know this layout. Accept only the exact saved table.
    api.validate = lambda t: app.args.layout if t == new else layout.validate(t)
    return record, old, new


def trial(app, api, layout, record, old, new):
    work = app.work
    sparse = work / 'linux-root.parts'
    part = new.part('linux_rootfs')
    identity = dict(serial=app.args.serial, layout=app.args.layout, guid=part.guid,
                    size=part.size, plan=sha(work / 'dual.json'))
    flash_rootfs.snapshot(app.fb)
    if app.args.resume:
        need(not (work / 'trial.json').exists(), 'Trial already completed')
        need((sparse / 'progress.json').is_file(), 'No root flash checkpoint')
        flash_rootfs.validate(sparse, identity)
        app.connect()
        app.check_memory()
        need(app.table == new, 'Live GPT differs from saved plan')
        info = app.boot_info()
        need(info['boot_a']['sha256'] == sha(app.file('installer')) and
             all(info[n] == record['current'][n] for n in api.TRIPLET if n != 'boot_a'),
             'Boot partitions changed')
        to_fastboot(app)
    else:
        stage_root(app.args.rootfs, part, sparse, identity, app.args.full_overwrite)
        prepare_trial(app, layout, record, old, new)
    flash_rootfs.flash(app.fb, sparse, identity, app.args.resume)
    start_trial(app, api, new)


def prepare_trial(app, layout, record, old, new):
    work = app.work
    app.connect()
    app.check_memory()
    need(app.table == old and app.boot_info() == record['current'], 'Device changed since preparation')
    to_fastboot(app)
    flash_rootfs.snapshot(app.fb)
    app.park_boot()
    need(layout.parse(app.channel.run('installer-device inspect')) == old, 'GPT changed before write')
    disk = layout.CFG['disk']
    app.channel.run('blockdev --setrw ' + disk)
    app.channel.run(shlex.join(layout.commands(old, new)))
    need('No problems found' in app.channel.run('sgdisk --verify ' + disk), 'Invalid GPT')
    need(layout.parse(app.channel.run('installer-device inspect')) == new, 'Unexpected GPT after write')
    to_fastboot(app)
    for part in new.parts[14:]:
        need(int(app.fb.variable('partition-size:' + part.name), 16) == part.size,
             'Stale fastboot partition ' + part.name)
    flash_rootfs.snapshot(app.fb)
    for name in ('userdata', 'metadata'):
        app.fb.run('erase', name)
    for name, path in ((layout.ESP_NAME, work / 'esp.sparse'), (layout.NVRAM_NAME, work / 'nvram.sparse')):
        app.fb.flash(name, path)


def start_trial(app, api, new):
    work = app.work
    app.reconnect()
    need(app.table == new, 'Wrong GPT before trial')
    app.channel.run('installer-device clear-boot-state')
    to_fastboot(app)
    target = work / 'boot-target.img'
    digest = sha(target)
    need(digest == json.loads((work / 'dual.json').read_text())['hashes']['boot-target.img'],
         'Boot image changed during staging')
    app.fb.run('boot', target)
    api.save_json(work / 'trial.json', {'sha256': digest, 'plan': sha(work / 'dual.json')})
    print('Temporary boot only. Verify Arch and clear attempts before commit.')


def finish(app, api, record, new):
    target = app.work / 'boot-target.img'
    trial_record = json.loads((app.work / 'trial.json').read_text())
    need(trial_record == {'sha256': sha(target), 'plan': sha(app.work / 'dual.json')}, 'Trial mismatch')
    app.connect()
    app.check_memory()
    need(app.table == new, 'Trial GPT changed')
    info = app.boot_info()
    need(info['boot_a']['sha256'] == sha(app.file('installer')) and
         all(info[n] == record['current'][n] for n in api.TRIPLET if n != 'boot_a'),
         'Boot partitions changed')
    check_trial(app.channel.run('installer-device check-default-boot'))
    to_fastboot(app)
    app.state = {'verified_boot_sha256': trial_record['sha256']}
    app.resume_command = lambda: 'Retry commit only after inspecting the saved backup'
    app.flash_verified_boot(target)
    print('Permanent boot_a verified. Tablet left in fastboot.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--layout', choices=MENUS, default='android-linux')
    subs = parser.add_subparsers(dest='action', required=True)
    builder = subs.add_parser('build')
    for option in ('inputs', 'installer'):
        builder.add_argument('--' + option, type=Path, required=True)
    for action in ('prepare', 'trial', 'commit', 'restore'):
        cmd = subs.add_parser(action)
        cmd.add_argument('--serial', required=True)
        cmd.add_argument('--work', required=True, type=Path)
        if action == 'prepare':
            cmd.add_argument('--android-gib', type=int)
        if action == 'trial':
            source = cmd.add_mutually_exclusive_group(required=True)
            source.add_argument('--rootfs', type=Path)
            source.add_argument('--resume', action='store_true')
            cmd.add_argument('--full-overwrite', action='store_true')
        if action in ('trial', 'restore'):
            cmd.add_argument('--erase-android', action='store_true', required=True)
        if action == 'commit':
            cmd.add_argument('--arch-booted', action='store_true', required=True)
    args = parser.parse_args()
    if args.action == 'trial' and args.resume and args.full_overwrite:
        parser.error('Cannot change sparse mode on resume')
    if args.action == 'prepare':
        if args.layout == 'linux' and args.android_gib is not None:
            parser.error('--android-gib is unavailable for Linux-only installation')
        if args.layout == 'android-linux' and args.android_gib is None:
            parser.error('--android-gib is required for Android + Arch')
    os.umask(0o077)
    os.environ['LC_ALL'] = 'C'
    args.upstream = args.upstream.resolve()
    args.bundle = args.bundle.resolve()
    api, layout = upstream(args.upstream)
    if args.action == 'build':
        return build(args, api)
    need(re.fullmatch(r'[A-Za-z0-9_-]+', args.serial), 'Invalid fastboot serial')
    args.work = args.work.resolve()
    need(not args.work.is_relative_to(ROOT) and not args.work.is_relative_to(args.upstream),
         'Place private backups outside source trees')
    args.backup = args.work / 'backup'
    args.port = args.android_backup = args.installer_image = args.next_boot = None
    args.fastboot = 'fastboot'
    args.execute = args.action == 'commit'
    args.erase_android = getattr(args, 'erase_android', False)
    app = api.Installer(args)
    try:
        transact(app, api, layout)
    finally:
        if app.channel:
            app.channel.close()


def transact(app, api, layout):
    args = app.args
    need(app.manifest['layout'] == args.layout and app.manifest['revision'] == PIN,
         'Expected a bundle for the requested layout and revision')
    app.verify_files(['installer', 'esp', 'uefi_esp', 'stage0'])
    if args.action in ('prepare', 'restore'):
        flash_rootfs.snapshot(app.fb)
    if args.action == 'prepare':
        if args.layout == 'linux':
            args.android_gib = layout.CFG['android_gib']
        args.work.mkdir(mode=0o700)
        return prepare(app, api, layout)
    record, old, new = load_plan(app, api, layout)
    if args.action == 'trial':
        return trial(app, api, layout, record, old, new)
    if args.action == 'commit':
        return finish(app, api, record, new)
    app.connect()
    need(app.table in (old, new), 'Unrecognized recovery target')
    app.restore_android()


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f'unixnu-dual: {exc}')
