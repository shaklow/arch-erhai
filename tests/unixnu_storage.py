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
             for p in new.CFG['protected']]
    parts.append(new.Partition(15, new.CFG['userdata_first_lba'], size - 6,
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
