#!/usr/bin/env bash
# Build isolated artifacts. Never feed the standard kernel publication workflow.
set -euo pipefail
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
git -C "$source_dir" apply "$project"/kernel/{opd2413,pogo,erhai-headset,iris-decode-order}.patch
python3 "$project/charging/stage.py" "$source_dir"
export ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-}
args=(-C "$source_dir" "O=$out" LOCALVERSION=-perpetua-erhai-ufcs3)
source "$project/kernel/configure.sh"
"$source_dir/scripts/config" --file "$out/.config" -m CHARGER_SC8547 -m CHARGER_SC8547_SVOOC \
    -m OPLUS_UFCS_CLASS -m BATTERY_QCOM_BATTMGR
make "${args[@]}" olddefconfig
for opt in CHARGER_SC8547 CHARGER_SC8547_SVOOC OPLUS_UFCS_CLASS BATTERY_QCOM_BATTMGR; do
    grep -qx "CONFIG_$opt=m" "$out/.config"
done
if grep -Eq '^CONFIG_(CHARGER_SC8547A|CHARGER_ERHAI_PPS)=' "$out/.config"; then exit 1; fi
make "${args[@]}" -j"${JOBS:-$(nproc)}" drivers/power/supply/{sc8547_svooc,sc8547_charger,qcom_battmgr}.o drivers/power/supply/ufcs/
dtb=qcom/sm8750-oneplus-erhai.dtb
make "${args[@]}" -j"${JOBS:-$(nproc)}" Image "$dtb" modules
board=$out/arch/arm64/boot/dts/$dtb
bash "$project/kernel/check-dtb.sh" "$board"
test -s "$out/drivers/power/supply/ufcs/ufcs_class.ko"
modinfo -F parm "$out/drivers/power/supply/sc8547_svooc.ko" | grep '^ufcs_buck:'
modinfo -F depends "$out/drivers/power/supply/sc8547_svooc.ko" | grep ufcs_class
release=$(make -s "${args[@]}" kernelrelease)
[[ $release == 7.3.7-perpetua-erhai-ufcs3 ]]
dest=$out/candidate
make "${args[@]}" INSTALL_MOD_PATH="$dest" INSTALL_MOD_STRIP=1 modules_install
rm -f "$dest/lib/modules/$release/build" "$dest/lib/modules/$release/source"
cp "$out/arch/arm64/boot/Image" "$dest/Image"
cp "$board" "$dest/sm8750-erhai.dtb"
cp "$out/.config" "$dest/config"
printf '%s\n' "$release" >"$dest/kernelrelease"
tar -C "$dest" -cf - . | zstd -q -T0 -o "$out/charging-candidate.tar.zst"
