#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare or flash Arch sparse parts from a completed Arch + macOS install with or without Android."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

if __package__:
    from .unixnu_dual import PIN, capture, need, stage_root, sha, flash_rootfs
else:
    from unixnu_dual import PIN, capture, need, stage_root, sha, flash_rootfs


MAC_LAYOUTS = ('android-linux-macos', 'linux-macos')


def planned_root(layout, state, serial, size, expected_layout=None):
    need(state['layout'] in MAC_LAYOUTS and state['serial'] == serial and
         (expected_layout is None or state['layout'] == expected_layout),
         'Wrong layout or device')
    steps = state['completed']
    need('arch_sha256' not in state and 'arch:linux_rootfs' not in steps,
         'Tablet installation manages this Arch root. Refusing to overwrite it.')
    host = 'flash-boot:boot_a' in steps
    tablet = (state.get('mode') == 'install' and state.get('esp') is True and
              {'erase:linux_rootfs', 'files:macos_esp', 'boot:boot_a'}.issubset(steps))
    need(not state.get('keep_android_linux') and (host or tablet),
         'Expected a completed fresh install')
    saved = state['table']
    parts = [layout.Partition(**p) for p in saved['parts']]
    table = layout.Table(**{**saved, 'parts': parts})
    need(layout.identify(table)['name'] == 'opd2413' and layout.validate(table) == 'linux-macos' and
         [p.name for p in parts[15:]] == ['linux_rootfs', 'macos_esp', 'macos_nvram', 'macos'],
         'Expected a unified Linux root')
    part = table.part('linux_rootfs')
    need(uuid.UUID(part.guid).int and part.size == size, 'Root identity or fastboot size mismatch')
    return part


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--rootfs', type=Path)
    mode.add_argument('--flash', action='store_true', help='erase and flash linux_rootfs on a fresh installation')
    mode.add_argument('--resume', action='store_true', help='continue a previously started flash')
    parser.add_argument('--full-overwrite', action='store_true')
    for name in ('upstream', 'state', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--layout', choices=MAC_LAYOUTS, help='require this installation layout')
    parser.add_argument('--serial', required=True)
    parser.add_argument('--partition-size', type=lambda s: int(s, 0), required=True)
    args = parser.parse_args()
    os.umask(0o077)
    os.environ['LC_ALL'] = 'C'
    repo = args.upstream.resolve()
    need(capture('git', '-C', repo, 'rev-parse', 'HEAD') == PIN, 'Wrong upstream revision')
    sys.path.insert(0, str(repo / 'tools/installer'))
    import layout
    from transport import Fastboot

    part = planned_root(layout, json.loads(args.state.read_text()), args.serial, args.partition_size, args.layout)
    identity = dict(serial=args.serial, guid=part.guid, size=part.size, plan=sha(args.state))
    if args.rootfs:
        stage_root(args.rootfs.resolve(), part, args.output.absolute(), identity, args.full_overwrite)
    else:
        if args.full_overwrite:
            parser.error('--full-overwrite only applies to image preparation')
        flash_rootfs.flash(Fastboot(args.serial), args.output.absolute(), identity, args.resume)
    print(f'linux_rootfs PARTUUID={part.guid.lower()} size={part.size:#x}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f'unixnu-root: {exc}')
