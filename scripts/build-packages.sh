#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || $EUID == 0 ]]; then
    echo "Usage as an unprivileged Arch build user: $0 OUTPUT_DIRECTORY" >&2
    exit 2
fi

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -p -- "$1"
export PKGDEST
PKGDEST=$(realpath -- "$1")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

for recipe in "$project"/packages/*/PKGBUILD; do
    source_dir=$(dirname -- "$recipe")
    package=$(basename -- "$source_dir")
    if [[ $package == erhai-firmware-local && -z ${ERHAI_FIRMWARE_PACKAGING:-} ]]; then
        continue
    fi
    cp -a -- "$source_dir" "$work/$package"
    (
        cd -- "$work/$package"
        makepkg --clean --nodeps --noconfirm
    )
done
