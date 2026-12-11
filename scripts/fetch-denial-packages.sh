#!/usr/bin/env bash
set -euo pipefail

if ! [[ ($# == 1 && ! -e $1 && ! -L $1) || ($# == 2 && $1 == --verify && -d $2) ||
        ($# == 3 && $1 == --copy && -d $2 && ! -e $3 && ! -L $3) ]]; then
    echo "Usage: $0 NEW_OUTPUT_DIRECTORY | --verify PACKAGE_DIRECTORY | --copy PACKAGE_DIRECTORY NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi

lock=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/sources.lock
if [[ $1 == --verify ]]; then
    out=$(realpath -e -- "$2")
    work=$(mktemp -d)
    packages=$out
else
    out=$(realpath -m -- "${@: -1}")
    work=$(mktemp -d -- "$(dirname -- "$out")/.denial.XXXXXXXX")
    packages=$work/packages
    mkdir -- "$packages"
fi
trap 'rm -rf -- "$work"' EXIT
install -d -m 0700 "$work/gpg"
gpg_verify=(gpg --batch --no-autostart --homedir "$work/gpg")

fingerprint=$(jq -er .denial.repo_key_fingerprint "$lock")
key=$packages/denial-repo-key.asc
if [[ $1 == --copy ]]; then
    cp -- "$2/denial-repo-key.asc" "$key"
elif [[ $1 != --verify ]]; then
    key_url=$(jq -er .denial.repo_key_url "$lock")
    base=$(jq -er .denial.package_base_url "$lock")
    curl -fsSL --retry 2 -o "$key" -- "$key_url"
fi
downloaded=$(
    "${gpg_verify[@]}" --with-colons --show-keys "$key" |
        awk -F : '$1=="pub" {count++} $1=="fpr" && fpr=="" {fpr=$10} END {if(count==1) print fpr}'
)
if [[ $downloaded != "$fingerprint" ]]; then
    echo "Denial repository key does not match the lock." >&2
    exit 1
fi
"${gpg_verify[@]}" --import "$key"

jq -er '.denial.packages[] | [.filename,.sha256] | @tsv' "$lock" > "$work/packages.tsv"
while IFS=$'\t' read -r filename hash; do
    archive=$packages/$filename
    if [[ $1 == --copy ]]; then
        cp -- "$2/$filename" "$2/$filename.sig" "$packages/"
    elif [[ $1 != --verify ]]; then
        encoded=${filename//:/%3A}
        curl -fsSL --retry 2 -o "$archive" -- "$base/$encoded"
        curl -fsSL --retry 2 -o "$archive.sig" -- "$base/$encoded.sig"
    fi
    printf '%s  %s\n' "$hash" "$archive" | sha256sum --check
    "${gpg_verify[@]}" --verify "$archive.sig" "$archive"
done < "$work/packages.tsv"
if [[ $1 != --verify ]]; then
    mv -T -- "$packages" "$out"
fi
