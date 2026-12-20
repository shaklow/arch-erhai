#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Prepare a dedicated upstream checkout. Never change an existing source tree.
set -euo pipefail
theme=()
if [[ ${1:-} == --stock-picker ]]; then
    theme=(stock)
    shift
fi
if [[ ${1:-} == --theme && ${#theme[@]} == 0 ]]; then
    [[ $# -ge 3 && -f $2 && $3 != --prebuilt ]] || { echo "Use --theme ZIP with a source build" >&2; exit 2; }
    theme=("$2")
    shift 2
fi
prebuilt=false
if [[ ${1:-} == --prebuilt ]]; then
    prebuilt=true
    shift
fi
if (( $# < 1 || $# > 2 )) || [[ $1 == --* || ($prebuilt == true && ${#theme[@]} != 0) ]]; then
    echo "Usage: $0 [--prebuilt | --stock-picker | --theme ZIP] NEW_DIRECTORY [LOCAL_PINNED_CHECKOUT]" >&2
    exit 2
fi
root=$(cd "$(dirname "$0")/.." && pwd)
dest=$1
[[ ! -e $dest && ! -L $dest ]] || { echo "Choose a new directory" >&2; exit 1; }
pin=$(jq -er .unixnu.commit "$root/sources.lock")
if (( $# == 2 )); then
    [[ $(git -C "$2" rev-parse HEAD) == "$pin" ]] || { echo "Wrong local revision" >&2; exit 1; }
    git clone --no-local --depth 1 --no-checkout -- "$2" "$dest"
else
    git clone --depth 1 --no-checkout --branch "$(jq -er .unixnu.ref "$root/sources.lock")" \
        -- "$(jq -er .unixnu.repository "$root/sources.lock")" "$dest"
fi
git -C "$dest" checkout --detach "$pin"
[[ $(git -C "$dest" rev-parse HEAD) == "$pin" ]]
git -C "$dest" apply --index --check "$root/patches/unixnu/0001-single-linux-rootfs.patch"
git -C "$dest" apply --index "$root/patches/unixnu/0001-single-linux-rootfs.patch"
git -C "$dest" diff --cached --check
if [[ $prebuilt == true ]]; then
    echo "Using upstream firmware with fixed Arch and fallback entries. Use tools/build bundle --prebuilt auto."
else
    python3 "$root/scripts/stage-series.py" "$dest" "${theme[@]}"
fi
echo "Prepared Arch single-root UniXNU installer (linux-macos or android-linux-macos) in $dest at $pin"
