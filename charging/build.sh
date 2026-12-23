#!/usr/bin/env bash
# Default linux-erhai: Ubuntu charging protocols with Denial PLC.
set -euo pipefail
check_only=false
if [[ ${1-} == --check-only ]]; then check_only=true; shift; fi
[[ $# == 2 ]] || { echo "Usage: bash charging/build.sh LINUX_CHECKOUT EMPTY_OUTPUT" >&2; exit 2; }
project=$(cd "$(dirname "$0")/.." && pwd)
source=$(realpath "$1")
mkdir -p "$2"
out=$(realpath "$2")
[[ -z $(ls -A "$out") && "$out" != "$source"/* ]]
commit=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["perpetua_kernel"]["commit"])' "$project/sources.lock")
tmp=$(mktemp -d)
cleanup() {
    git -C "$source" worktree remove --force "$tmp/linux" || true
    rmdir "$tmp"
}
trap cleanup EXIT
git -C "$source" worktree add --detach "$tmp/linux" "$commit"
source_dir=$tmp/linux
git -C "$source_dir" apply "$project"/kernel/{opd2413,pogo,erhai-headset,iris-decode-order,ath12k-erhai}.patch
series=${ERHAI_SERIES:-linux-erhai}
[[ $series == linux-erhai || $series == linux-erhai-testing ]]
git -C "$source_dir" apply "$project/kernel/dpu-shared-ctl.patch"
if [[ $series == linux-erhai-testing ]]; then
    git -C "$source_dir" apply "$project/kernel/testing-therm-pinctrl.patch"
fi
bash "$project/tests/dpu/check.sh" "$source_dir/drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c"
python3 "$project/charging/stage.py" "$source_dir"
bash "$project/tests/battmgr/check.sh" "$source_dir/drivers/power/supply/qcom_battmgr.c"
export ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-}
expected=$(ERHAI_SERIES="$series" bash -c 'source "$1"; echo "$_release"' _ "$project/packages/linux-erhai/PKGBUILD")
[[ $expected =~ ^[0-9]+\.[0-9]+\.[0-9]+-perpetua-erhai-(testing-)?[0-9]+$ ]]
args=(-C "$source_dir" "O=$out" "LOCALVERSION=-${expected#*-}")
source "$project/kernel/configure.sh"
"$source_dir/scripts/config" --file "$out/.config" -d CHARGER_SC8547 -d CHARGER_SC8547_SVOOC \
    -m CHARGER_SC8547A -m OPLUS_UFCS_CLASS -m CHARGER_ERHAI_PPS
if [[ $series == linux-erhai-testing ]]; then
    "$source_dir/scripts/config" --file "$out/.config" -e FRAMEBUFFER_CONSOLE
fi
make "${args[@]}" olddefconfig
for opt in CHARGER_SC8547A OPLUS_UFCS_CLASS CHARGER_ERHAI_PPS BATTERY_QCOM_BATTMGR; do
    grep -qx "CONFIG_$opt=m" "$out/.config"
done
if [[ $series == linux-erhai-testing ]]; then
    grep -qx 'CONFIG_FRAMEBUFFER_CONSOLE=y' "$out/.config"
    grep -qx 'CONFIG_VT_HW_CONSOLE_BINDING=y' "$out/.config"
fi
if grep -Eq '^CONFIG_CHARGER_SC8547(_SVOOC)?=' "$out/.config"; then exit 1; fi
dtb=qcom/sm8750-oneplus-erhai.dtb
if $check_only; then
    make "${args[@]}" "$dtb"
    bash "$project/kernel/check-dtb.sh" "$out/arch/arm64/boot/dts/$dtb"
    [[ $(make -s "${args[@]}" kernelrelease) == "$expected" ]]
    exit 0
fi
make "${args[@]}" -j"${JOBS:-$(nproc)}" Image "$dtb" modules
bash "$project/kernel/check-ath12k.sh" "$out"
board=$out/arch/arm64/boot/dts/$dtb
bash "$project/kernel/check-dtb.sh" "$board"
[[ $(fdtget "$board" /pmic-glink compatible) == oneplus,pad2pro-pmic-glink* ]]
release=$(make -s "${args[@]}" kernelrelease)
[[ $release == "$expected" ]]
dest=$out/candidate
make "${args[@]}" INSTALL_MOD_PATH="$dest" INSTALL_MOD_STRIP=1 modules_install
rm -f "$dest/lib/modules/$release/build" "$dest/lib/modules/$release/source"
cp "$out/arch/arm64/boot/Image" "$dest/Image"
cp "$board" "$dest/sm8750-erhai.dtb"
cp "$out/.config" "$dest/config"
printf '%s\n' "$release" >"$dest/kernelrelease"
tar -C "$dest" -cf - . | zstd -q -T0 -o "$out/charging-candidate.tar.zst"
# Verify the archive that will be uploaded, including the module release.
tar --zstd -tf "$out/charging-candidate.tar.zst" > "$out/candidate-files"
for module in sc8547a qcom_battmgr erhai_pps ufcs_class qcom-iris; do
    grep -E "^\\./lib/modules/$release/kernel/.*/${module}\\.ko(\\.(zst|xz|gz))?$" "$out/candidate-files"
done
if grep -E '/sc8547_(charger|svooc)\.ko(\.|$)' "$out/candidate-files"; then exit 1; fi

# Retain the stand-alone candidate artifact and also export the standard pair.
stage=$out
headers=$out/headers
mkdir "$headers"
cp "$out/charging-candidate.tar.zst" "$stage/perpetua-kernel-arm64.tar.zst"
ERHAI_HEADERS_DEST=$headers make "${args[@]}" run-command \
    'KBUILD_RUN_COMMAND="$(srctree)/scripts/package/install-extmod-build" "$$ERHAI_HEADERS_DEST"'
install -m 0644 "$out/.config" "$out/System.map" "$headers/"
printf '%s\n' "$release" > "$headers/kernelrelease"

tar -C "$headers" -cf - . | zstd -q -T0 -o "$stage/perpetua-kernel-headers-arm64.tar.zst"
(
    cd -- "$stage"
    sha256sum perpetua-kernel{,-headers}-arm64.tar.zst > SHA256SUMS
)
