# SPDX-License-Identifier: GPL-2.0-only
"""Verified, restartable linux_rootfs writes. Never flash another partition here."""
import fcntl
import json
import os
import tempfile

if __package__:
    from .ext4_sparse import BLOCK, HEADER, CHUNK, RAW, FILL, SKIP, digest, header, require
else:
    from ext4_sparse import BLOCK, HEADER, CHUNK, RAW, FILL, SKIP, digest, header, require


def snapshot(fb):
    status = fb.variable('snapshot-update-status')
    require(status == 'none', f'Android snapshot-update-status={status}; expected none. '
            'Stop and resolve the OTA before installation. Do not cancel an active merge automatically.')


def save(path, record):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
        json.dump(record, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def validate(folder, identity):
    manifest = folder / 'manifest.json'
    fingerprint = digest(manifest)
    data = json.loads(manifest.read_text())
    require(data['version'] == 1 and data['identity'] == identity and data['parts'],
            'Wrong tablet, partition or installation plan')
    blocks = identity['size'] // BLOCK
    checksums = ''.join(f"{part['sha256']}  {part['name']}\n" for part in data['parts'])
    require((folder / 'SHA256SUMS').read_text() == checksums, 'Inconsistent checksum list')
    end = 0
    for index, part in enumerate(data['parts'], 1):
        name = f'part-{index:03d}.img'
        path = folder / name
        require(part['name'] == name and not path.is_symlink() and path.is_file()
                and digest(path) == part['sha256'], 'Changed or missing ' + name)
        with path.open('rb') as stream:
            raw = stream.read(HEADER.size)
            require(len(raw) == HEADER.size, 'Truncated header')
            chunks = HEADER.unpack(raw)[-2]
            require(raw == header(blocks, chunks), 'Wrong sparse header')
            pos = written = 0
            for _ in range(chunks):
                raw = stream.read(CHUNK.size)
                require(len(raw) == CHUNK.size, 'Truncated chunk')
                kind, reserved, count, size = CHUNK.unpack(raw)
                lengths = {RAW: count * BLOCK, FILL: 4, SKIP: 0}
                require(kind in lengths and not reserved and count and pos + count <= blocks
                        and size == CHUNK.size + lengths[kind], 'Invalid sparse chunk')
                if kind != SKIP:
                    require(pos >= end and (not data['full'] or pos == end), 'Overlapping or missing writes')
                    end = pos + count
                    written += count
                    if kind == FILL:
                        require(stream.read(4) == bytes(4), 'Expected zero FILL')
                    else:
                        stream.seek(count * BLOCK, 1)
                pos += count
            require(pos == blocks and written and written * BLOCK == part['written']
                    and stream.tell() == path.stat().st_size, 'Invalid sparse part extent')
    require(not data['full'] or end == blocks, 'Incomplete full overwrite')
    return fingerprint, data['parts']


def flash(fb, folder, identity, resume=False):
    with (folder / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fingerprint, parts = validate(folder, identity)
        state = folder / 'progress.json'
        require(state.exists() == resume, 'Use --resume only for a previously started flash')
        progress = json.loads(state.read_text()) if resume else dict(manifest=fingerprint, next=0, completed=[])
        start = progress['next']
        require(progress['manifest'] == fingerprint and type(start) is int and 0 <= start <= len(parts),
                'Changed manifest or invalid checkpoint')
        require(progress['completed'] == [p['sha256'] for p in parts[:start]], 'Checkpoint mismatch')
        snapshot(fb)
        require(fb.variable('current-slot') == 'a' and fb.variable('is-userspace') == 'no'
                and fb.variable('unlocked').lower() in ('true', 'yes'), 'Expected unlocked bootloader slot A')
        require(int(fb.variable('partition-size:linux_rootfs'), 16) == identity['size'],
                'Live linux_rootfs size changed')
        if not resume:
            fb.run('erase', 'linux_rootfs')
            save(state, progress)
        for index in range(start, len(parts)):
            part = parts[index]
            path = folder / part['name']
            require(digest(path) == part['sha256'], 'Changed ' + part['name'])
            print(f"linux_rootfs {index+1}/{len(parts)}: {part['name']} ({part['written']/2**20:.1f} MiB)",
                  flush=True)
            fb.flash('linux_rootfs', path)
            progress['completed'].append(part['sha256'])
            progress['next'] = index + 1
            save(state, progress)
        print('All linux_rootfs parts acknowledged by fastboot.')
