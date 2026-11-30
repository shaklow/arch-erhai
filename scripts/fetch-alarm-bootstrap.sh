#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
    echo "Usage: $0 NEW_ARCH_LINUX_ARM_ARCHIVE" >&2
    exit 2
fi
lock=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/sources.lock
output=$(realpath -m -- "$1")
if [[ -e $output || -L $output ]]; then
    echo "Choose a new archive filename." >&2
    exit 1
fi
work=$(mktemp -d -- "$(dirname -- "$output")/.alarm.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
url=$(jq -er .alarm_bootstrap.url "$lock")
hash=$(jq -er .alarm_bootstrap.sha256 "$lock")
signer=$(jq -er .alarm_bootstrap.signer "$lock")
key_repository=$(jq -er .alarm_bootstrap.keyring_repository "$lock")
key_commit=$(jq -er .alarm_bootstrap.keyring_commit "$lock")
curl -fsSL --retry 3 "$url" -o "$work/alarm.tar.gz"
curl -fsSL --retry 3 "$url.sig" -o "$work/alarm.tar.gz.sig"
printf '%s  %s\n' "$hash" "$work/alarm.tar.gz" | sha256sum --check
git init -q "$work/keyring"
git -C "$work/keyring" fetch --depth=1 "$key_repository" "$key_commit"
git -C "$work/keyring" show FETCH_HEAD:packager/builder.asc > "$work/builder.asc"
mkdir -m 0700 "$work/gpg"
gpg --homedir "$work/gpg" --batch --import "$work/builder.asc"
gpg --homedir "$work/gpg" --batch --status-fd 1 --verify \
    "$work/alarm.tar.gz.sig" "$work/alarm.tar.gz" > "$work/gpg-status"
grep -F "[GNUPG:] VALIDSIG $signer " "$work/gpg-status"
ln -- "$work/alarm.tar.gz" "$output"
