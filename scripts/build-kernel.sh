#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
    echo "Usage: $0 LINUX_CHECKOUT OUTPUT_DIRECTORY" >&2
    exit 2
fi

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source_dir=$(realpath -- "$1")
mkdir -p -- "$2"
out=$(realpath -- "$2")
commit=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ubuntu_kernel"]["commit"])' "$project/sources.lock")
if [[ $(git -C "$source_dir" rev-parse HEAD) != "$commit" ||
      -n $(git -C "$source_dir" status --porcelain --untracked-files=no) ]]; then
    echo "Use a clean Ubuntu kernel checkout at $commit." >&2
    exit 1
fi
if [[ $out == "$source_dir" || $out == "$source_dir/"* ]]; then
    echo "Use an output directory outside the kernel checkout." >&2
    exit 1
fi
if ! command -v pahole >/dev/null; then
    echo "Install pahole to build the shared kernel with BTF." >&2
    exit 1
fi
export ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-}
export KBUILD_BUILD_USER=arch-erhai KBUILD_BUILD_HOST=builder
KBUILD_BUILD_TIMESTAMP=$(git -C "$source_dir" show -s --format=%cD "$commit")
export KBUILD_BUILD_TIMESTAMP

# Restore the caller's clean checkout even after a failed build.
patch=$project/kernel/erhai-headset.patch
git -C "$source_dir" apply --check "$patch"
git -C "$source_dir" apply "$patch"
stage=
cleanup() {
    if [[ -n $stage ]]; then rm -rf -- "$stage"; fi
    git -C "$source_dir" apply --reverse "$patch"
}
trap cleanup EXIT

config_root=$source_dir/arch/arm64/configs
args=(-C "$source_dir" "O=$out" LOCALVERSION=-arch-erhai-v102h1)
make "${args[@]}" defconfig
"$source_dir/scripts/kconfig/merge_config.sh" -m -O "$out" "$out/.config" \
    "$config_root/sm8750-peripherals.config" "$config_root/sm8750-desktop.config" \
    "$config_root/erhai-firstboot.config"
"$source_dir/scripts/config" --file "$out/.config" \
    --enable EFI --enable EFI_STUB --enable EFI_ARMSTUB_DTB_LOADER \
    --enable BLK_DEV_INITRD --disable LOCALVERSION_AUTO
make "${args[@]}" olddefconfig
for option in SND_SOC_WCD939X SND_SOC_WCD939X_SDW SND_SOC_WCD_MBHC TYPEC_MUX_WCD939X_USBSS; do
    grep -Eq "^CONFIG_$option=(y|m)$" "$out/.config" || {
        echo "Missing headset support CONFIG_$option." >&2
        exit 1
    }
done
for option in TYPEC EFI EFI_STUB EFI_ARMSTUB_DTB_LOADER BLK_DEV_INITRD SCSI_UFSHCD SCSI_UFS_QCOM DEBUG_INFO_BTF DEBUG_INFO_BTF_MODULES; do
    if ! grep -qx "CONFIG_$option=y" "$out/.config"; then
        echo "Kernel configuration did not enable CONFIG_$option." >&2
        exit 1
    fi
done
make "${args[@]}" -j"${JOBS:-$(nproc)}" Image qcom/sm8750-erhai.dtb modules
release=$(make -s "${args[@]}" kernelrelease)
stage=$(mktemp -d "$out/.artifacts.XXXXXXXX")
image=$stage/kernel
headers=$stage/headers
mkdir -p -- "$image" "$headers"
make "${args[@]}" INSTALL_MOD_PATH="$image" INSTALL_MOD_STRIP=1 modules_install
rm -f -- "$image/lib/modules/$release/build" "$image/lib/modules/$release/source"
install -m 0644 "$out/arch/arm64/boot/Image" "$image/Image"
install -m 0644 "$out/arch/arm64/boot/dts/qcom/sm8750-erhai.dtb" "$image/sm8750-erhai.dtb"
install -m 0644 "$out/.config" "$image/config"
printf '%s\n' "$release" > "$image/kernelrelease"

# Use Kbuild's module packaging helper so generated headers, symbols and
# userspace build tools match this exact kernel configuration.
ERHAI_HEADERS_DEST=$headers make "${args[@]}" run-command \
    'KBUILD_RUN_COMMAND="$(srctree)/scripts/package/install-extmod-build" "$$ERHAI_HEADERS_DEST"'
install -m 0644 "$out/.config" "$out/System.map" "$headers/"
printf '%s\n' "$release" > "$headers/kernelrelease"

tar -C "$image" -cf - . | zstd -q -T0 -o "$stage/ubuntu-kernel-arm64.tar.zst"
tar -C "$headers" -cf - . | zstd -q -T0 -o "$stage/ubuntu-kernel-headers-arm64.tar.zst"
(
    cd -- "$stage"
    sha256sum ubuntu-kernel{,-headers}-arm64.tar.zst > SHA256SUMS
)
mv -- "$stage"/ubuntu-kernel{,-headers}-arm64.tar.zst "$stage/SHA256SUMS" "$out/"
