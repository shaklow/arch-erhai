#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 6 ]]; then
    echo "Usage: $0 STUB.EFI IMAGE DTB INITRAMFS CMDLINE_FILE OUTPUT.EFI" >&2
    exit 2
fi

stub=$1
image=$2
dtb=$3
initrd=$4
cmdline_file=$5
output=$6
for input in "$stub" "$image" "$dtb" "$initrd" "$cmdline_file"; do
    [[ -f $input && -s $input ]] || { echo "Missing input: $input" >&2; exit 1; }
done
if [[ $output != *.efi || -e $output || -L $output ]]; then
    echo "Use a new .efi filename in a build output directory." >&2
    exit 1
fi
cmdline=$(<"$cmdline_file")
if [[ $cmdline == *$'\n'* || ! $cmdline =~ (^|[[:space:]])root=PARTUUID=[0-9a-fA-F-]+($|[[:space:]]) ]]; then
    echo "Supply one kernel command line with an explicit root=PARTUUID= value." >&2
    exit 1
fi

stage=$(mktemp --directory -- "$(dirname -- "$output")/.uki.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
ukify build --efi-arch aa64 --stub "$stub" --linux "$image" --devicetree "$dtb" \
    --initrd "$initrd" --cmdline "@$cmdline_file" --output "$stage/image.efi"
ukify inspect "$stage/image.efi"
# Use a hard link so a concurrent build cannot replace an existing output.
ln -- "$stage/image.efi" "$output"
