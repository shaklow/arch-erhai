#!/usr/bin/python
"""Opt-in confirmation of an enrolled UniXNU boot. Only Phonewave writes GPT."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time
import zlib

LABEL = Path('/dev/disk/by-partlabel')
CHOSEN = Path('/proc/device-tree/chosen')
ENROLLED = Path('/etc/erhai/slot-success.json')
MASK = Path('/etc/systemd/system/slot-success.service')
EXCLUSIONS = Path('/etc/pacman.d/noextract.conf')
HEALTH = Path('/etc/slot-success.conf')
TOOL = '/usr/bin/slot-success'
UNIT = 'erhai-slot-success.service'
OLD = 'NoExtract = usr/bin/slot-success usr/lib/slot-success/* usr/lib/systemd/system/multi-user.target.wants/slot-success.service'
NEW = 'NoExtract = usr/lib/systemd/system/multi-user.target.wants/slot-success.service'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def output(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def flags(attrs):
    bits = set()
    for field in attrs.split():
        if field.startswith('GUID:'):
            bits.update(map(int, field[5:].split(',')))
    return bits


def slots():
    table = {}
    for slot in 'ab':
        label = 'boot_' + slot
        node = (LABEL / label).resolve(strict=True)
        disk = output('lsblk', '-ndo', 'PKNAME', node)
        need(re.fullmatch('sd[a-z]+', disk), 'Unexpected UFS disk')
        gpt = json.loads(output('sfdisk', '--json', '/dev/' + disk))['partitiontable']
        need(gpt['label'] == 'gpt', 'Not GPT')
        part, = [p for p in gpt['partitions'] if p.get('name') == label]
        need(Path(part['node']) == node, 'Partition label mismatch')
        table[slot] = flags(part.get('attrs', ''))
    return table


def select(table, suffixes):
    active = [s for s, bits in table.items() if 50 in bits]
    need(len(active) == 1, 'Expected one active A/B slot')
    slot = active[0]
    need(all(s == slot for s in suffixes), 'Boot arguments disagree with active slot')
    need(55 not in table[slot], 'Slot is unbootable')
    return slot


def boot_slot(table):
    suffixes = []
    for path in (CHOSEN/'erhai,abl-bootargs', Path('/proc/cmdline'), Path('/proc/bootconfig')):
        if path.exists():
            text = path.read_bytes().replace(b'\0', b' ').decode()
            suffixes.extend(re.findall(r'(?:^|\s)androidboot\.slot_suffix\s*=\s*"?_([ab])"?(?=\s|$)', text))
    return select(table, suffixes)


def check_misc(data, installed):
    need(len(data) == 32832, 'Short misc read')
    need(not any(data[:32]) and not any(data[64:832]), 'Pending bootloader/recovery request')
    # AOSP misc_virtual_ab_message, packed at SYSTEM_SPACE_OFFSET_IN_MISC.
    version, magic, status = struct.unpack_from('<BIB', data, 32768)
    need((version, magic) == (2, 0x56740AB0), 'Unknown virtual A/B state')
    # AOSP fastboot snapshot-update cancel can leave CANCELLED in misc.
    # Only allow this after identity() verified a standalone Stage 0.
    if status == 4 and installed in (0x08, 0x0c):
        return 'CANCELLED'
    name = {1: 'UNKNOWN', 2: 'SNAPSHOTTED', 3: 'MERGING', 4: 'CANCELLED'}.get(status, 'INVALID')
    need(status == 0, f'Android snapshot state {status} ({name}), expected NONE')
    return 'NONE'


def check_stage(image, android):
    need(image[:8] == b'ANDROID!' and len(image) >= 4096, 'Invalid boot header')
    size = struct.unpack_from('<I', image, 8)[0]
    version = struct.unpack_from('<I', image, 40)[0]
    need(version in (2, 4) and 0 < size <= len(image)-4096, 'Unexpected boot format')
    kernel = image[4096:4096+size]
    if kernel.startswith(b'\x1f\x8b'):
        stream = zlib.decompressobj(31)
        kernel = stream.decompress(kernel, 256 << 20)
        need(stream.eof, 'Truncated or oversized kernel')
    magic = b'STAGE0-META-V1\0\0'
    pos = kernel.find(magic)
    need(kernel[56:60] == b'ARMd' and kernel.count(magic) == 1 and pos+272 <= len(kernel),
         'Missing UniXNU Stage 0')
    offset, _, embedded, uefi, length = struct.unpack_from('<QIIQQ', kernel, pos+16)
    branch = struct.unpack_from('<I', kernel, 4)[0]
    need(branch >> 26 == 5 and 4 + ((branch & 0x3ffffff) << 2) == offset <= pos
         and embedded == int(android) and length and uefi + length <= len(kernel),
         'Stage 0 or installed OS mismatch')


def identity(slot):
    need(Path('/etc/erhai/boot-mode').read_text().strip() == 'unixnu', 'Not UniXNU')
    mask, = struct.unpack('>I', (CHOSEN/'erhai,installed-os').read_bytes())
    need(mask in (8, 10, 12, 14), 'Unexpected installed OS mask')
    root = os.stat('/').st_dev
    need(os.stat(LABEL/'linux_rootfs').st_rdev == root and os.stat('/boot').st_dev == root,
         'Arch root/boot mismatch')
    fs, opts, guid = output('findmnt', '-nro', 'FSTYPE,OPTIONS,PARTUUID', '/').split()
    need(fs == 'ext4' and 'rw' in opts.split(',') and
         'root=PARTUUID='+guid.lower() in Path('/proc/cmdline').read_text().split(),
         'Unexpected root mount or PARTUUID')
    devinfo = LABEL/'devinfo'
    if devinfo.exists():
        with devinfo.open('rb') as stream:
            need(stream.read(6) != b'DEVI\x03\x00', 'Unexpected devinfo slot backend')
    values = dict(slot=slot, root=guid.lower(), installed=mask)
    with (LABEL/('boot_'+slot)).open('rb') as stream:
        image = stream.read((128 << 20) + 1)
    need(len(image) <= 128 << 20, 'Oversized boot partition')
    check_stage(image, bool(mask & 2))
    values['boot'] = hashlib.sha256(image).hexdigest()
    for name in ('vbmeta', 'init_boot', 'vendor_boot'):
        with (LABEL/(name+'_'+slot)).open('rb') as stream:
            values[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return values


def preflight():
    need(MASK.is_symlink() and MASK.readlink() == Path('/dev/null'), 'Stock service must remain masked')
    need(not Path('/var/lib/pacman/db.lck').exists(), 'Pacman transaction running')
    need(subprocess.run(['systemctl', 'is-active', '--quiet', 'sshd.service']).returncode == 0,
         'sshd.service must be active')
    table = slots()
    slot = boot_slot(table)
    current = identity(slot)
    with (LABEL/'misc').open('rb') as stream:
        snapshot = check_misc(stream.read(32832), current['installed'])
    return current, 54 in table[slot], snapshot


def save(path, text):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(stream.name, 0o644)
    os.replace(stream.name, path)


def migrate():
    # Change only our own legacy exclusion. Never enable the upstream service.
    need(EXCLUSIONS.is_file() and not EXCLUSIONS.is_symlink(), 'Unexpected pacman configuration')
    original = EXCLUSIONS.read_text()
    lines = original.splitlines()
    if OLD in lines:
        need(lines.count(OLD) == 1, 'Duplicate exclusions')
        save(EXCLUSIONS, ''.join(NEW + line[len(OLD):] if line.rstrip('\n') == OLD else line
                                 for line in original.splitlines(keepends=True)))
    else:
        need(NEW in lines, 'Unknown NoExtract configuration')
    if not all(os.access(path, os.X_OK) for path in (TOOL, '/usr/lib/slot-success/qbootctl')):
        # Old images recorded the package as installed but skipped the binaries.
        subprocess.run(['pacman', '-S', 'denial-phone/slot-success'], check=True)
    for path in (TOOL, '/usr/lib/slot-success/qbootctl'):
        need(os.access(path, os.X_OK) and output('pacman', '-Qqo', path) == 'slot-success',
             'Missing official slot-success files')


def apply():
    table = slots()
    if 54 in table[boot_slot(table)]:
        print('Already successful. No writes.')
        return
    delay = 60 - float(Path('/proc/uptime').read_text().split()[0])
    if delay > 0:
        time.sleep(delay)
    state = subprocess.run(['systemctl', 'is-system-running', '--wait'], text=True,
                           stdout=subprocess.PIPE, timeout=300)
    need(state.stdout.strip() == 'running', 'System is not healthy')
    need(HEALTH.read_text().splitlines() == ['units=sshd.service', 'settle=60'],
         'Start the managed service, not the worker directly')
    subprocess.run(['erhai-boot', 'verify'], check=True)
    current, successful, _ = preflight()
    need(current == json.loads(ENROLLED.read_text()), 'Boot identity changed; check OTA state before re-enrolling')
    if successful:
        print('Already successful. No writes.')
        return
    need(output(TOOL, 'running') == current['slot'], 'Phonewave detected a different slot')
    subprocess.run([TOOL, 'mark'], check=True)
    table = slots()
    need(boot_slot(table) == current['slot'] and 54 in table[current['slot']], 'Mark readback failed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['status', 'enable', 'disable', 'apply'])
    args = parser.parse_args()
    need(os.geteuid() == 0, 'Run as root')
    os.environ['PATH'] = '/usr/bin:/usr/sbin:/bin:/sbin'
    if args.action == 'disable':
        ENROLLED.unlink(missing_ok=True)
        subprocess.run(['systemctl', 'disable', UNIT], check=True)
        return
    if args.action == 'apply':
        with open('/run/erhai-slot-success.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            apply()
        return
    for name, bits in slots().items():
        retries = sum(1 << i for i in range(3) if 51+i in bits)
        print(f'boot_{name} active={int(50 in bits)} successful={int(54 in bits)} '
              f'retry-count={retries} unbootable={int(55 in bits)}')
    current, successful, snapshot = preflight()
    print('UniXNU slot', current['slot'], f'snapshot={snapshot} sshd=active successful={int(successful)}')
    print('Enrollment:', ('matches' if json.loads(ENROLLED.read_text()) == current else 'changed')
          if ENROLLED.exists() else 'none')
    if args.action == 'status':
        return
    need(input('After backup, with no pending Android OTA, type boot_'+current['slot']+
               ' to authorize marking this boot successful: ') == 'boot_'+current['slot'], 'Cancelled')
    migrate()
    need(preflight()[0] == current, 'Boot changed during preparation')
    need(output(TOOL, 'running') == current['slot'], 'Slot mismatch')
    subprocess.run(['systemctl', 'daemon-reload'], check=True)
    save(ENROLLED, json.dumps(current) + '\n')
    try:
        subprocess.run(['systemctl', 'start', '--wait', UNIT], check=True)
        table = slots()
        need(boot_slot(table) == current['slot'] and 54 in table[current['slot']],
             'No successful mark; inspect the service journal')
        subprocess.run(['systemctl', 'enable', UNIT], check=True)
    except BaseException:
        ENROLLED.unlink(missing_ok=True)
        raise


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, struct.error, zlib.error, EOFError) as error:
        sys.exit(f'erhai-slot-success: {error}')
