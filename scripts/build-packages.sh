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
if [[ -n ${ERHAI_KERNEL_DIST:-} ]]; then
    ERHAI_KERNEL_DIST=$(realpath -e -- "$ERHAI_KERNEL_DIST")
    export ERHAI_KERNEL_DIST
fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

for recipe in "$project"/packages/*/PKGBUILD; do
    source_dir=$(dirname -- "$recipe")
    package=$(basename -- "$source_dir")
    if [[ $package == erhai-firmware-local && -z ${ERHAI_FIRMWARE_PACKAGING:-} ]]; then
        continue
    fi
    if [[ $package == linux-erhai && -z ${ERHAI_KERNEL_DIST:-} ]]; then
        continue
    fi
    cp -a -- "$source_dir" "$work/$package"
    if [[ $package == erhai-boot ]]; then
        cp -- "$project"/boot/uki/* "$work/$package/"
    fi
    (
        cd -- "$work/$package"
        makepkg --clean --nodeps --noconfirm
    )
done
