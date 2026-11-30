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
export ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-}
export KBUILD_BUILD_USER=arch-erhai KBUILD_BUILD_HOST=builder
KBUILD_BUILD_TIMESTAMP=$(git -C "$source_dir" show -s --format=%cD "$commit")
export KBUILD_BUILD_TIMESTAMP

config_root=$source_dir/arch/arm64/configs
args=(-C "$source_dir" "O=$out" LOCALVERSION=-arch-erhai)
make "${args[@]}" defconfig
"$source_dir/scripts/kconfig/merge_config.sh" -m -O "$out" "$out/.config" \
    "$config_root/sm8750-peripherals.config" "$config_root/erhai-firstboot.config"
"$source_dir/scripts/config" --file "$out/.config" \
    --enable EFI --enable EFI_STUB --enable EFI_ARMSTUB_DTB_LOADER \
    --enable BLK_DEV_INITRD --disable LOCALVERSION_AUTO
make "${args[@]}" olddefconfig
for option in EFI EFI_STUB EFI_ARMSTUB_DTB_LOADER BLK_DEV_INITRD SCSI_UFSHCD SCSI_UFS_QCOM; do
    if ! grep -qx "CONFIG_$option=y" "$out/.config"; then
        echo "Kernel configuration did not enable CONFIG_$option." >&2
        exit 1
    fi
done
make "${args[@]}" -j"${JOBS:-$(nproc)}" Image qcom/sm8750-erhai.dtb modules
release=$(make -s "${args[@]}" kernelrelease)
stage=$(mktemp -d "$out/.artifacts.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
make "${args[@]}" INSTALL_MOD_PATH="$stage" modules_install
rm -f -- "$stage/lib/modules/$release/build" "$stage/lib/modules/$release/source"
install -m 0644 "$out/arch/arm64/boot/Image" "$stage/Image"
install -m 0644 "$out/arch/arm64/boot/dts/qcom/sm8750-erhai.dtb" "$stage/sm8750-erhai.dtb"
install -m 0644 "$out/.config" "$stage/config"
printf '%s\n' "$release" > "$stage/kernelrelease"
tar -C "$stage" -cf - . | zstd -q -T0 -o "$stage.tar.zst"
mv -- "$stage.tar.zst" "$out/ubuntu-kernel-arm64.tar.zst"
