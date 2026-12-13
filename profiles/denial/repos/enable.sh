#!/usr/bin/env bash
# Run inside the installed Arch system, after pacman-key --init and --populate.
set -euo pipefail

keys=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
enable_repos() (
    local conf=$1 active tmp new name
    active=$(pacman-conf --config "$conf" --repo-list)
    if grep -Fxq denial-phone <<< "$active"; then
        echo "Disable the full [denial-phone] repository before using the reviewed feed." >&2
        return 1
    fi
    tmp=$(mktemp "$conf.XXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    cp -p -- "$conf" "$tmp"
    new=$(
        if ! grep -Fxq myarchrepo <<< "$active"; then
            cat <<'REPO'
[myarchrepo]
SigLevel = Required
Server = https://github.com/shaklow/my-arch-repo/releases/download/packages-$arch

REPO
        fi
        if ! grep -Fxq denial <<< "$active"; then
            cat <<'REPO'
[denial]
SigLevel = Required
Server = https://packages.denialwm.org/arch/$arch

REPO
        fi
    )
    if [[ -n $new ]]; then
        awk -v repos="$new" '
            !added && /^[[:space:]]*\[core\][[:space:]]*$/ { print repos "\n"; added=1 }
            { print }
            END { if (!added) exit 1 }
        ' "$conf" > "$tmp"
    fi
    active=$(pacman-conf --config "$tmp" --repo-list)
    for name in myarchrepo denial; do
        grep -Fxq "$name" <<< "$active" || return 1
    done
    (
        cd "$keys"
        sha256sum --strict --check <<'SUMS'
0d21433a01904b7126521d92595f93f8d5fad0263b9547487832476dfabb0f48  myarchrepo.asc
1b388fda64771cdc2b02695b1d418d354d5afe6bc001d69816f1c4ec43bc4b9c  denial.asc
SUMS
        pacman-key --add myarchrepo.asc denial.asc
        pacman-key --lsign-key 38E378A8C6A8B675A7409D975E6CB40C1A5C6EF8 AE4108FA5E91E26BE0EE331E0F5B3AD16E023091
    )
    if [[ -n $new ]]; then
        cp -pn -- "$conf" "$conf.before-erhai"
        mv -f -- "$tmp" "$conf"
    fi
)

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    [[ $EUID == 0 && $(uname -m) == aarch64 ]] || { echo 'Run as root on Arch Linux ARM.' >&2; exit 1; }
    enable_repos /etc/pacman.conf
fi
