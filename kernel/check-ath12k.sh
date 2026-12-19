#!/usr/bin/env bash
# Verify the built objects in both series before stripping and packaging.
set -euo pipefail
dir=$1/drivers/net/wireless/ath/ath12k
grep -qx 'CONFIG_ATH12K=m' "$1/.config"
grep -aFq 'MHI RDDM before reset' "$dir/mhi.o"
grep -aFq 'QMI FW_READY during recovery' "$dir/qmi.o"
grep -aFq 'firmware restarted during bring-up' "$dir/core.o"
test -s "$dir/ath12k.ko"
test -s "$dir/wifi7/dp_rx.o"
