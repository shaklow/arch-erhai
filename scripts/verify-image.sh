#!/usr/bin/env bash
set -euo pipefail

if ! [[ ($# == 1 || ($# == 3 && $2 == --profile && $3 == denial)) && -f $1 && ! -L $1 ]]; then
    echo "Usage: $0 REGULAR_IMAGE_FILE [--profile denial]" >&2
    exit 2
fi
image=$(realpath -e -- "$1")
e2fsck -fn "$image"
if [[ $(e2label "$image") != arch-erhai ]]; then
    echo "Image does not have the expected ext4 label." >&2
    exit 1
fi
paths=(/usr/bin/pacman /etc/pacman.conf /etc/systemd/system/multi-user.target.wants/NetworkManager.service)
if [[ ${3-} == denial ]]; then
    paths+=(/usr/share/wayland-sessions/denial.desktop /usr/lib/sddm/sddm.conf.d/40-erhai.conf
        /etc/systemd/system/display-manager.service /etc/systemd/system/default.target
        /usr/lib/denial/flutter/lib/libflutter_engine.so)
fi
for path in "${paths[@]}"; do
    if ! debugfs -R "stat $path" "$image" 2>/dev/null | grep -q '^Inode:'; then
        echo "Image is missing $path." >&2
        exit 1
    fi
done
