#!/bin/bash
set -euo pipefail
root=$(mktemp -d)
truncate -s 12G scratch.ext4
mkfs.ext4 -q -m 0 -E nodiscard -L arch-erhai scratch.ext4
mount -o loop scratch.ext4 "$root"
trap 'umount "$root"' EXIT
cat payload/root.zst.* > test.tar.zst
python3 - "$root" <<'PY'
from pathlib import Path
import sys
from tablet.arch_payload import extract, configure
root = Path(sys.argv[1])
extract(Path('test.tar.zst'), root)
configure(root, 'cc444444-1111-2222-3333-444444444444')
assert not (root/'etc/pacman.d/gnupg').exists()
assert not list((root/'etc/ssh').glob('ssh_host_*'))
assert not (root/'etc/machine-id').read_bytes()
assert (root/'usr/lib/systemd/system/denial.service').is_file()
PY
packages/erhai-boot/erhai-boot --root "$root" verify
umount "$root"
trap - EXIT
e2fsck -fn scratch.ext4
