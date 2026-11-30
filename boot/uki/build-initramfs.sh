#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 || -e $2 || -L $2 ]]; then
    echo "Usage: $0 KERNEL_ARTIFACT_DIRECTORY NEW_INITRAMFS_FILE" >&2
    exit 2
fi

boot=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
kernel=$(realpath -e -- "$1")
output=$2
release=$(<"$kernel/kernelrelease")
if [[ ! $release =~ ^[a-zA-Z0-9._+-]+$ || ! -d $kernel/lib/modules/$release ]]; then
    echo "The kernel artifact is missing modules for its release." >&2
    exit 1
fi

work=$(mktemp -d -- "$(dirname -- "$output")/.initramfs.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkinitcpio --nopost -c "$boot/mkinitcpio.conf" -r "$kernel" \
    -k "$release" -g "$work/initramfs.img"
lsinitcpio "$work/initramfs.img" > "$work/files.txt"
grep -qx 'init' "$work/files.txt"
grep -Fxq "usr/lib/modules/$release/" "$work/files.txt"
ln -- "$work/initramfs.img" "$output"
