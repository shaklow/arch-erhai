#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || -e $1 || -L $1 ]]; then
    echo "Usage: $0 NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi

lock=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/sources.lock
out=$(realpath -m -- "$1")
work=$(mktemp -d -- "$(dirname -- "$out")/.denial.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
install -d -m 0700 "$work/gpg"
mkdir -- "$work/packages"

fingerprint=$(jq -er .denial.repo_key_fingerprint "$lock")
key_url=$(jq -er .denial.repo_key_url "$lock")
base=$(jq -er .denial.package_base_url "$lock")
curl -fsSL --retry 2 -o "$work/packages/denial-repo-key.asc" -- "$key_url"
downloaded=$(
    gpg --homedir "$work/gpg" --batch --with-colons --show-keys "$work/packages/denial-repo-key.asc" |
        awk -F : '$1=="pub" {count++} $1=="fpr" && fpr=="" {fpr=$10} END {if(count==1) print fpr}'
)
if [[ $downloaded != "$fingerprint" ]]; then
    echo "Denial repository key does not match the lock." >&2
    exit 1
fi
gpg --homedir "$work/gpg" --batch --import "$work/packages/denial-repo-key.asc"

jq -er '.denial.packages[] | [.filename,.sha256] | @tsv' "$lock" > "$work/packages.tsv"
while IFS=$'\t' read -r filename hash; do
    encoded=${filename//:/%3A}
    archive=$work/packages/$filename
    curl -fsSL --retry 2 -o "$archive" -- "$base/$encoded"
    curl -fsSL --retry 2 -o "$archive.sig" -- "$base/$encoded.sig"
    printf '%s  %s\n' "$hash" "$archive" | sha256sum --check
    gpg --homedir "$work/gpg" --batch --verify "$archive.sig" "$archive"
done < "$work/packages.tsv"
mv -T -- "$work/packages" "$out"
