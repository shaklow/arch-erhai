#!/usr/bin/env bash
# Optional one-time migration after a verified boot of a fixed-name series.
set -euo pipefail
[[ $# == 0 || ($# == 1 && $1 == --remove) ]] || exit 2
erhai-boot verify
running=$(uname -r)
shopt -s nullglob
markers=(/usr/lib/erhai/series/linux-erhai*)
((${#markers[@]})) && grep -Fqx -- "$running" "${markers[@]}" || {
    echo 'Boot a fixed-name kernel and verify it before retiring versioned packages.' >&2
    exit 1
}
installed=$(pacman -Qq)
legacy=()
while read -r name; do
    if [[ $name =~ ^linux-erhai-(headers-)?[0-9]+\.[0-9]+\.[0-9]+-perpetua-erhai-[0-9]+$ ]]; then
        legacy+=("$name")
    fi
done <<< "$installed"
if ((${#legacy[@]})); then
    printf '%s\n' "${legacy[@]}"
    if [[ ${1:-} == --remove ]]; then
        pacman -R -- "${legacy[@]}"
    fi
fi
