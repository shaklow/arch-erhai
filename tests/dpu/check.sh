#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sed -n '/^static bool _dpu_encoder_trigger_flush(/,/^}/p' "$1" > "$work/kickoff.inc"
sed -n '/^static void _dpu_encoder_kickoff_phys(struct dpu_encoder_virt \*dpu_enc)$/,/^}/p' "$1" >> "$work/kickoff.inc"
gcc -Wall -Wextra -Werror -I"$work" "$here/kickoff.c" -o "$work/check"
"$work/check"
