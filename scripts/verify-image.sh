#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || ! -f $1 || -L $1 ]]; then
    echo "Usage: $0 REGULAR_IMAGE_FILE" >&2
    exit 2
fi
image=$(realpath -e -- "$1")
e2fsck -fn "$image"
if [[ $(e2label "$image") != arch-erhai ]]; then
    echo "Image does not have the expected ext4 label." >&2
    exit 1
fi
for path in /usr/bin/pacman /etc/pacman.conf "/etc/systemd/system/multi-user.target.wants/NetworkManager.service"; do
    if ! debugfs -R "stat $path" "$image" 2>/dev/null | grep -q '^Inode:'; then
        echo "Image is missing $path." >&2
        exit 1
    fi
done
