#!/usr/bin/env bash
set -euo pipefail

case ${ERHAI_SERIES:-linux-erhai} in
    linux-erhai|linux-erhai-testing) exec bash "$(dirname "$0")/../charging/build.sh" "$@" ;;
    linux-erhai-lts) ;;
    *) echo 'Unsupported kernel series' >&2; exit 2 ;;
esac
check_only=false
if [[ ${1-} == --check-only ]]; then
    check_only=true
    shift
fi
if [[ $# != 2 ]]; then
    echo "Usage: $0 [--check-only] LINUX_CHECKOUT OUTPUT_DIRECTORY" >&2
    exit 2
fi

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source_dir=$(realpath -- "$1")
mkdir -p -- "$2"
out=$(realpath -- "$2")
commit=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["perpetua_kernel"]["commit"])' "$project/sources.lock")
if [[ $(git -C "$source_dir" rev-parse HEAD) != "$commit" ||
      -n $(git -C "$source_dir" status --porcelain --untracked-files=no) ]]; then
    echo "Use a clean Perpetua kernel checkout at $commit." >&2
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
patches=("$project"/kernel/{opd2413,pogo,erhai-headset,iris-decode-order,ath12k-erhai,dsi-boot-stream}.patch)
git -C "$source_dir" apply --check "${patches[@]}"
git -C "$source_dir" apply "${patches[@]}"
stage=
cleanup() {
    if [[ -n $stage ]]; then rm -rf -- "$stage"; fi
    git -C "$source_dir" apply --reverse "${patches[@]}"
}
trap cleanup EXIT

release=$(ERHAI_SERIES=linux-erhai-lts bash -c 'source "$1"; echo "$_release"' _ "$project/packages/linux-erhai/PKGBUILD")
[[ $release =~ ^[0-9]+\.[0-9]+\.[0-9]+-perpetua-erhai-lts-[0-9]+$ ]]
args=(-C "$source_dir" "O=$out" "LOCALVERSION=-${release#*-}")
source "$project/kernel/configure.sh"
[[ $(make -s "${args[@]}" kernelrelease) == "$release" ]] || {
    echo "Unexpected kernel release, expected $release" >&2
    exit 1
}
dtb=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["perpetua_kernel"]["dtb"])' "$project/sources.lock")
[[ $dtb == qcom/sm8750-oneplus-erhai.dtb ]]
if $check_only; then
    cpp -nostdinc -I "$source_dir/include" -undef -D__DTS__ -x assembler-with-cpp \
        "$source_dir/arch/arm64/boot/dts/${dtb%.dtb}.dts" |
        dtc -I dts -O dtb -o "$out/erhai-check.dtb" -
    bash "$project/kernel/check-dtb.sh" "$out/erhai-check.dtb"
    printf 'Configuration and board checks passed for %s\n' "$release"
    exit 0
fi
make "${args[@]}" -j"${JOBS:-$(nproc)}" Image "$dtb" modules
bash "$project/kernel/check-ath12k.sh" "$out"
bash "$project/kernel/check-dtb.sh" "$out/arch/arm64/boot/dts/$dtb"
stage=$(mktemp -d "$out/.artifacts.XXXXXXXX")
image=$stage/kernel
headers=$stage/headers
mkdir -p -- "$image" "$headers"
make "${args[@]}" INSTALL_MOD_PATH="$image" INSTALL_MOD_STRIP=1 modules_install
rm -f -- "$image/lib/modules/$release/build" "$image/lib/modules/$release/source"
install -m 0644 "$out/arch/arm64/boot/Image" "$image/Image"
install -m 0644 "$out/arch/arm64/boot/dts/$dtb" "$image/sm8750-erhai.dtb"
install -m 0644 "$out/.config" "$image/config"
printf '%s\n' "$release" > "$image/kernelrelease"

# Use Kbuild's module packaging helper so generated headers, symbols and
# userspace build tools match this exact kernel configuration.
ERHAI_HEADERS_DEST=$headers make "${args[@]}" run-command \
    'KBUILD_RUN_COMMAND="$(srctree)/scripts/package/install-extmod-build" "$$ERHAI_HEADERS_DEST"'
install -m 0644 "$out/.config" "$out/System.map" "$headers/"
printf '%s\n' "$release" > "$headers/kernelrelease"

tar -C "$image" -cf - . | zstd -q -T0 -o "$stage/perpetua-kernel-arm64.tar.zst"
tar -C "$headers" -cf - . | zstd -q -T0 -o "$stage/perpetua-kernel-headers-arm64.tar.zst"
(
    cd -- "$stage"
    sha256sum perpetua-kernel{,-headers}-arm64.tar.zst > SHA256SUMS
)
mv -- "$stage"/perpetua-kernel{,-headers}-arm64.tar.zst "$stage/SHA256SUMS" "$out/"
