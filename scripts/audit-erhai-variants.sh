#!/usr/bin/env bash
# Compare pinned OnePlusOSS module trees. Optional argument is an existing Git clone.
set -euo pipefail
url=https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750.git
if (( $# == 0 )); then
    repo=$(mktemp -d)
    trap 'rm -rf -- "$repo"' EXIT
    git init -q "$repo"
    git -C "$repo" remote add origin "$url"
else
    repo=$1
fi
source_git() { git -C "$repo" "$@"; }
base=kernel_platform/qcom/opensource/devicetree/oplus
audit_pair() {
    local version=$1 cn=$2 global=$3 tree overlay data count=0 charge
    if (( fetch )); then
        source_git fetch -q --no-tags --depth=1 --filter=blob:none origin "$cn" "$global"
    fi
    tree=$(source_git rev-parse "$cn^{tree}")
    echo "Android $version  $tree"
    if [[ $tree != "$(source_git rev-parse "$global^{tree}")" ]]; then
        source_git diff --name-status --no-renames "$cn" "$global"
        return 1
    fi
    for overlay in $(source_git ls-tree --name-only "$cn:$base" | grep -E '^erhai-[0-9]{5}(-eu)?-sun-overlay(-DVT)?\.dts$'); do
        data=$(source_git show "$cn:$base/$overlay")
        echo "$overlay"
        grep -E 'oplus,(project|hw|gauge|region)-id =|#include "oplus_(chg|pogo)' <<<"$data"
        grep -Fq '#include "sensor/erhai-sensor-24924.dtsi"' <<<"$data"
        grep -Fq '#include "tp/erhai-oplus-tp-24924.dtsi"' <<<"$data"
        ((count+=1))
    done
    [[ $count == 10 ]] || { echo "Review overlay coverage ($count)" >&2; return 1; }
    for charge in 24924 24976 24976-eu; do
        echo "oplus-chg-$charge.dtsi"
        source_git show "$cn:$base/oplus_chg/erhai/oplus-chg-$charge.dtsi" |
            grep -E '#include|region_id|CHG_PROTOCOL_[A-Z]+ +[0-9]'
    done
}
fetch=$(( $# == 0 ))
audit_pair 15.0.1 7d01699867ef791119cb9178b2bb5ce0dca36652 e88857998f11f13eab8d2e09b944ddab2ec8007a
audit_pair 16.0.0 cc463675855afb8702a263f415330a240f5cd919 1328964c65419be8d970f05cd61f15de5cc81cd8
