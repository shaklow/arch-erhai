#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
source_file=$1
# Compile the actual staged helper, not a second copy of the policy.
sed -n '/^#define QCOM_BATTMGR_SERVICE_WAIT /,/^}/p' "$source_file" > "$work/service.inc"
test "$(grep -Fc 'init_completion(&battmgr->service_ready);' "$source_file")" = 1
test "$(grep -Fc 'complete_all(&battmgr->service_ready);' "$source_file")" = 2
for kind in bat ac usb wls; do
    body=$(sed -n "/^static int qcom_battmgr_${kind}_get_property(/,/^}/p" "$source_file")
    grep -Fq 'if (!qcom_battmgr_service_wait(battmgr))' <<< "$body"
done
gcc -Wall -Wextra -Werror -I"$work" "$here/service.c" -o "$work/service"
"$work/service"
