#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare an offline Arch sparse image from a completed Arch + macOS install with or without Android."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

from unixnu_dual import PIN, capture, need, stage_root


MAC_LAYOUTS = ('android-linux-macos', 'linux-macos')


def planned_root(layout, state, serial, size, expected_layout=None):
    need(state['layout'] in MAC_LAYOUTS and state['serial'] == serial and
         (expected_layout is None or state['layout'] == expected_layout),
         'Wrong layout or device')
    need(not state.get('keep_android_linux') and 'flash-boot:boot_a' in state['completed'],
         'Expected a completed fresh install')
    saved = state['table']
    parts = [layout.Partition(**p) for p in saved['parts']]
    table = layout.Table(**{**saved, 'parts': parts})
    need(layout.validate(table) == 'linux-macos' and
         [p.name for p in parts[15:]] == ['linux_rootfs', 'macos_esp', 'macos_nvram', 'macos'],
         'Expected a unified Linux root')
    part = table.part('linux_rootfs')
    need(uuid.UUID(part.guid).int and part.size == size, 'Root identity or fastboot size mismatch')
    return part


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('upstream', 'state', 'rootfs', 'output'):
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
    import sparse

    part = planned_root(layout, json.loads(args.state.read_text()), args.serial, args.partition_size, args.layout)
    stage_root(sparse, args.rootfs.resolve(), part, args.output.absolute())
    print(f'linux_rootfs PARTUUID={part.guid.lower()} size={part.size:#x}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f'unixnu-root: {exc}')
