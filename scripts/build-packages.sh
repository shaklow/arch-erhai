#!/usr/bin/env bash
set -euo pipefail

if [[ $# == 0 || $EUID == 0 ]]; then
    echo "Usage as an unprivileged Arch build user: $0 OUTPUT_DIRECTORY [PACKAGE ...]" >&2
    exit 2
fi

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -p -- "$1"
export PKGDEST
PKGDEST=$(realpath -- "$1")
shift
if [[ -n ${ERHAI_KERNEL_DIST:-} ]]; then
    ERHAI_KERNEL_DIST=$(realpath -e -- "$ERHAI_KERNEL_DIST")
    export ERHAI_KERNEL_DIST
fi
if [[ -n ${ERHAI_SENSOR_ROM:-} ]]; then
    ERHAI_SENSOR_ROM=$(realpath -e -- "$ERHAI_SENSOR_ROM")
    export ERHAI_SENSOR_ROM
fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

packages=("$@")
if (( $# == 0 )); then
    for recipe in "$project"/packages/*/PKGBUILD; do
        package=$(basename -- "$(dirname -- "$recipe")")
        if [[ $package == erhai-firmware-local && -z ${ERHAI_FIRMWARE_PACKAGING:-} ]] ||
           [[ $package == erhai-sensor-rom-local && -z ${ERHAI_SENSOR_ROM:-} ]] ||
           [[ $package == linux-erhai && -z ${ERHAI_KERNEL_DIST:-} ]]; then
            continue
        fi
        packages+=("$package")
    done
fi

for package in "${packages[@]}"; do
    source_dir=$project/packages/$package
    if [[ ! $package =~ ^[a-z0-9-]+$ || ! -f $source_dir/PKGBUILD ]]; then
        echo "Unknown Erhai package: $package" >&2
        exit 1
    fi
    cp -a -- "$source_dir" "$work/$package"
    if [[ $package == erhai-boot ]]; then
        cp -- "$project"/boot/uki/* "$work/$package/"
        cp -- "$project"/boot/unixnu/unixnu*.toml "$work/$package/"
    fi
    (
        cd -- "$work/$package"
        makepkg --clean --nodeps --noconfirm
    )
done
