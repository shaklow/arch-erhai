"""Offline comparisons between upstream split GPT and patched unified GPT."""
from dataclasses import asdict, replace
import importlib.util
from pathlib import Path
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'installer'))
import unixnu_dual as dual
from unixnu_root import MAC_LAYOUTS, planned_root


def load(name, repo):
    spec = importlib.util.spec_from_file_location(name, Path(repo) / 'tools/installer/layout.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('unsafe plan accepted')


old, new = load('original', sys.argv[1]), load('patched', sys.argv[2])
for size in new.DISK_PRESETS.values():
    parts = [new.Partition(p['number'], p['first'], p['last'], p['name'], p['type'], str(uuid.uuid4()))
             for p in new.protected('opd2413')]
    parts.append(new.Partition(15, parts[-1].last + 1, size - 6,
                               'userdata', new.ANDROID, str(uuid.uuid4())))
    stock = new.Table(size, size - 6, str(uuid.uuid4()), parts)
    for mode in MAC_LAYOUTS:
        for android, linux in ((None, None), (64 if mode.startswith("android-") else None, 72)):
            args = dict(android_gib=android, linux_gib=linux)
            before = old.plan(stock, mode, 0, **args)
            after = new.plan(stock, mode, 0, **args)
            assert new.validate(before) == new.validate(after) == 'linux-macos'
            assert before.parts[:15] == after.parts[:15]
            for name in ('macos_esp', 'macos_nvram', 'macos'):
                left, right = before.part(name), after.part(name)
                assert (left.first, left.last, left.kind) == (right.first, right.last, right.kind)
            root = after.part('linux_rootfs')
            assert root.first == before.part('linux_rootfs').first and root.last == before.part('linux_data').last
            reject(new.keep_partitions, before, after)
            assert new.keep_partitions(after, after) == after
            after.parts[15] = replace(root, guid=str(uuid.uuid4()))
            state = dict(layout=mode, serial='test', completed=['flash-boot:boot_a'],
                         table=asdict(after))
            assert planned_root(new, state, 'test', root.size, mode).size == root.size
            tablet = dict(state, mode='install', esp=True,
                          completed=['erase:linux_rootfs', 'files:macos_esp', 'boot:boot_a'])
            assert planned_root(new, tablet, 'test', root.size, mode).guid == after.parts[15].guid
            reject(planned_root, new, dict(tablet, arch_sha256='a'*64), 'test', root.size)
            reject(planned_root, new, dict(tablet, completed=tablet['completed'] + ['arch:linux_rootfs']),
                   'test', root.size)
            for key in tablet['completed']:
                incomplete = dict(tablet, completed=[c for c in tablet['completed'] if c != key])
                reject(planned_root, new, incomplete, 'test', root.size)
            reject(planned_root, new, dict(tablet, mode='reinstall-macos'), 'test', root.size)
            reject(planned_root, new, dict(tablet, keep_android_linux=True), 'test', root.size)
            other = next(m for m in MAC_LAYOUTS if m != mode)
            reject(planned_root, new, state, 'test', root.size, other)
            reject(planned_root, new, dict(state, layout='macos'), 'test', root.size)
            reject(planned_root, new, dict(state, completed=[]), 'test', root.size)
            reject(planned_root, new, state, 'test', root.size - 4096)
            reject(planned_root, new, state, 'other', root.size)
            reject(planned_root, new, dict(state, keep_android_linux=True), 'test', root.size)
            reject(planned_root, new, dict(state, table=asdict(before)), 'test', root.size)
            reject(new.validate, replace(after, parts=after.parts[:15] + [replace(root, last=root.last+1)]
                                         + after.parts[16:]))

with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    source, grown = folder / 'base.ext4', folder / 'expanded.ext4'
    (folder / 'files').mkdir()
    (folder / 'files/probe').write_text('preserved')
    dual.run('mkfs.ext4', '-q', '-F', '-b', '4096', '-d', folder / 'files', source, '64M')
    digest = dual.sha(source)
    dual.expand_ext4(source, grown, 192 * 1024**2 - 5 * 4096)
    assert dual.sha(source) == digest
    assert dual.capture('debugfs', '-R', 'cat /probe', grown) == 'preserved'
    reject(dual.expand_ext4, source, grown, 4096)
print('Unified GPT, both macOS layouts and offline ext4 expansion checks passed')

# Reconstruct onto dirty storage and check every skipped block against ext4.
from ext4_sparse import BLOCK, HEADER, CHUNK, RAW, FILL, SKIP, WINDOW, encode
from flash_rootfs import validate

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    raw, restored = folder / 'base', folder / 'restored'
    files = folder / 'files'
    files.mkdir()
    (files / 'data').write_bytes(b'X' * (WINDOW + BLOCK))
    dual.run('mkfs.ext4', '-q', '-F', '-b', '4096', '-d', files, raw, '64M')
    identity = {'size': raw.stat().st_size}
    for full in (False, True):
        out = folder / str(full)
        encode(raw, out, identity, full=full, limit=WINDOW)
        _, parts = validate(out, identity)
        assert len(parts) > 1
        dirty = b'Z' * BLOCK
        restored.write_bytes(dirty * (identity['size'] // BLOCK))
        with restored.open('r+b') as target:
            for part in parts:
                with (out / part['name']).open('rb') as image:
                    target.seek(0)
                    for _ in range(HEADER.unpack(image.read(28))[-2]):
                        kind, _, n, length = CHUNK.unpack(image.read(12))
                        data = image.read(length - 12)
                        if kind == RAW:
                            target.write(data)
                        elif kind == FILL:
                            target.write(data * (n * BLOCK // 4))
                        else:
                            assert kind == SKIP
                            target.seek(n * BLOCK, 1)
                    assert target.tell() == identity['size']
        if full:
            assert dual.sha(raw) == dual.sha(restored)
        else:
            # dumpe2fs free ranges are independent of the sparse decoder.
            import re
            free = set()
            for line in dual.capture('dumpe2fs', raw).splitlines():
                if line.startswith('  Free blocks:'):
                    for lo, hi in re.findall(r'(\d+)(?:-(\d+))?', line):
                        free.update(range(int(lo), int(hi or lo) + 1))
            skipped = filled = 0
            with raw.open('rb') as before, restored.open('rb') as after:
                for index in range(identity['size'] // BLOCK):
                    a, b = before.read(BLOCK), after.read(BLOCK)
                    if a != b:
                        assert index in free and a == bytes(BLOCK) and b == dirty
                        skipped += 1
                    elif index not in free and b == bytes(BLOCK):
                        filled += 1
            assert skipped and filled
        dual.run('e2fsck', '-fn', restored)
print('Full-span part reconstruction, allocation and zero-fill checks passed')
