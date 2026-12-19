# SPDX-License-Identifier: GPL-2.0-only
"""Create full-span Android sparse parts for a fresh, offline Arch root."""
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

BLOCK = 4096
WINDOW = 4 << 20
LIMIT = 1800 << 20
MAGIC = 0xed26ff3a
RAW, FILL, SKIP = 0xcac1, 0xcac2, 0xcac3
HEADER = struct.Struct('<IHHHHIIII')
CHUNK = struct.Struct('<HHII')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def header(blocks, chunks):
    return HEADER.pack(MAGIC, 1, 0, HEADER.size, CHUNK.size, BLOCK, blocks, chunks, 0)


def extents(source, scratch, full):
    """Uncertain allocation, including any tail beyond ext4, is always written."""
    size = source.stat().st_size
    bitmap = None
    if not full:
        helper = scratch / 'bitmap'
        subprocess.run(['cc', '-O2', str(Path(__file__).with_name('ext4_bitmap.c')),
                        '-lext2fs', '-o', helper], check=True)
        bitmap = subprocess.check_output([helper, source])
        require(0 < len(bitmap) <= size // BLOCK, 'Unexpected ext4 bitmap length')
    zero = bytes(WINDOW)
    block_zero = bytes(BLOCK)
    next_data = 0
    with source.open('rb', buffering=0) as stream:
        for offset in range(0, size, WINDOW):
            length = min(WINDOW, size - offset)
            first = offset // BLOCK
            count = length // BLOCK
            allocation = (bitmap[first:first+count] if bitmap is not None else b'').ljust(count, b'\1')
            # A hole reads as zero, but even a hole must be written if allocated.
            if offset >= next_data and hasattr(os, 'SEEK_DATA'):
                try:
                    next_data = os.lseek(stream.fileno(), offset, os.SEEK_DATA)
                except OSError as exc:
                    if exc.errno not in (errno.ENXIO, errno.EINVAL, errno.ENOTSUP):
                        raise
                    next_data = size if exc.errno == errno.ENXIO else offset
            hole = next_data >= offset + length
            data = zero[:length] if hole else os.pread(stream.fileno(), length, offset)
            require(len(data) == length, 'Truncated raw root')
            # Classify zero blocks by allocation even in a window containing metadata.
            if not hole and data != zero[:length]:
                kinds = bytearray(allocation)
                for i in range(count):
                    if data[i*BLOCK:(i+1)*BLOCK] != block_zero:
                        kinds[i] = 2
            else:
                kinds = allocation
            for run in re.finditer(b'\x00+|\x01+|\x02+', kinds):
                kind = (SKIP, FILL, RAW)[kinds[run.start()]]
                payload = data[run.start()*BLOCK:run.end()*BLOCK] if kind == RAW else b''
                yield kind, run.end() - run.start(), payload
        require(os.fstat(stream.fileno()).st_size == size, 'Root length changed')


def encode(source, output, identity, full=False, limit=LIMIT):
    """Charge FILL at its expanded size. Each flash can independently address its blocks."""
    size = source.stat().st_size
    require(size > 0 and size % BLOCK == 0 and size == identity['size'], 'Invalid root size')
    require(WINDOW <= limit <= LIMIT and limit % BLOCK == 0, 'Invalid part size')
    total = size // BLOCK
    require(not output.exists() and not output.is_symlink(), 'Choose a fresh output directory')
    parts = []
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        scratch = Path(tmp)
        folder = scratch / 'parts'
        folder.mkdir()
        position = written = 0
        stream = None

        def chunk(kind, blocks, data=b''):
            nonlocal chunks
            if blocks:
                stream.write(CHUNK.pack(kind, 0, blocks, CHUNK.size + len(data)))
                stream.write(data)
                chunks += 1

        def finish():
            chunk(SKIP, total - end)
            stream.seek(0)
            stream.write(header(total, chunks))
            stream.close()
            parts.append(dict(name=path.name, sha256=digest(path), written=written * BLOCK))

        try:
            for kind, count, data in extents(source, scratch, full):
                if kind == SKIP:
                    position += count
                    continue
                if stream is None or (written + count) * BLOCK > limit:
                    if stream is not None:
                        finish()
                    path = folder / f'part-{len(parts)+1:03d}.img'
                    stream = path.open('xb')
                    stream.write(header(total, 0))
                    written = chunks = 0
                    end = 0
                chunk(SKIP, position - end)
                chunk(kind, count, data if kind == RAW else bytes(4))
                position += count
                end = position
                written += count
            require(position == total and stream is not None, 'Incomplete root image')
            finish()
        finally:
            if stream is not None:
                stream.close()
        manifest = dict(version=1, identity=identity, full=full, parts=parts)
        (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        (folder / 'SHA256SUMS').write_text(''.join(f"{p['sha256']}  {p['name']}\n" for p in parts))
        folder.rename(output)
    print(f"{len(parts)} parts, {sum(p['written'] for p in parts)/2**30:.2f} GiB to write, "
          f"{size/2**30:.2f} GiB logical")
