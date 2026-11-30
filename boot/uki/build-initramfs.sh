#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 || $# -gt 3 || (${3-} && $3 != --with-firmware) || -e $2 || -L $2 ]]; then
    echo "Usage: $0 KERNEL_ARTIFACT_DIRECTORY NEW_INITRAMFS_FILE [--with-firmware]" >&2
    exit 2
fi

boot=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
kernel=$(realpath -e -- "$1")
output=$2
module_root=$(realpath -e -- "${ERHAI_MODULE_ROOT:-$kernel}")
release=$(<"$kernel/kernelrelease")
if [[ ! $release =~ ^[a-zA-Z0-9._+-]+$ || ! -d $module_root/lib/modules/$release ]]; then
    echo "The kernel artifact is missing modules for its release." >&2
    exit 1
fi

hooks=()
if [[ ${3-} == --with-firmware ]]; then
    hooks=(--addhooks erhai-firmware)
fi
work=$(mktemp -d -- "$(dirname -- "$output")/.initramfs.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkinitcpio --nopost "${hooks[@]}" -c "$boot/mkinitcpio.conf" -r "$module_root" \
    -k "$release" -g "$work/initramfs.img"
lsinitcpio "$work/initramfs.img" > "$work/files.txt"
grep -qx 'init' "$work/files.txt"
grep -Fxq "usr/lib/modules/$release/" "$work/files.txt"
if [[ ${3-} == --with-firmware ]]; then
    python3 /usr/lib/erhai/firmware/verify.py --installed-paths \
        /usr/share/erhai-firmware/firmware-manifest.json > "$work/firmware.txt"
    while IFS= read -r path; do
        grep -Fxq "${path#/}" "$work/files.txt" || {
            echo "Missing initramfs firmware: $path" >&2
            exit 1
        }
    done < "$work/firmware.txt"
fi
ln -- "$work/initramfs.img" "$output"
