#!/usr/bin/env bash
set -euo pipefail

if ! [[ ($# == 3 || ($# == 5 && $4 == --profile && $5 =~ ^(denial|phonewave)$)) && $EUID == 0 && $3 =~ ^[1-9][0-9]*[MG]$ ]]; then
    echo "Usage as root: $0 ROOTFS.tar.zst NEW_IMAGE.ext4 SIZE [--profile denial|phonewave]" >&2
    exit 2
fi

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
archive=$(realpath -e -- "$1")
output=$2
if [[ $output != *.ext4 || -e $output || -L $output ]]; then
    echo "Choose a new regular .ext4 image filename." >&2
    exit 1
fi
profile_args=("${@:4}")
"$project/scripts/verify-rootfs.py" "$archive" "${profile_args[@]}"

work=$(mktemp -d -- "$(dirname -- "$output")/.image.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -- "$work/root"
tar --use-compress-program=zstd --numeric-owner --xattrs --xattrs-include='*' \
    --acls -xf "$archive" -C "$work/root"
truncate --size="$3" -- "$work/root.ext4"
mke2fs -q -t ext4 -F -m 0 -L arch-erhai -d "$work/root" "$work/root.ext4"
"$project/scripts/verify-image.sh" "$work/root.ext4" "${profile_args[@]}"
ln -- "$work/root.ext4" "$output"
