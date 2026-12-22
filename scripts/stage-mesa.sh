#!/usr/bin/env bash
set -euo pipefail

runtime_unroll=0
typed_ssbo=0
case ${1:-} in
    --a8xx-runtime-unroll)
        runtime_unroll=1
        shift
        ;;
    --a8xx-typed-ssbo)
        runtime_unroll=1
        typed_ssbo=1
        shift
        ;;
esac
if [[ $# != 1 ]]; then
    echo "Usage: $0 [--a8xx-runtime-unroll | --a8xx-typed-ssbo] NEW_RECIPE_DIRECTORY" >&2
    exit 2
fi

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
lock=$project/sources.lock
destination=$(realpath -m -- "$1")
if [[ -e $destination || -L $destination ]]; then
    echo "Choose a new recipe directory." >&2
    exit 1
fi
work=$(mktemp -d -- "$(dirname -- "$destination")/.mesa.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT

commit=$(jq -er .arch_mesa.commit "$lock")
archive_hash=$(jq -er .arch_mesa.archive_sha256 "$lock")
recipe_hash=$(jq -er .arch_mesa.pkgbuild_sha256 "$lock")
ubuntu_commit=$(jq -er .ubuntu_device.commit "$lock")
release=$(jq -er .arch_mesa.test_pkgrel "$lock")
if (( runtime_unroll )); then
    release=$(jq -er .arch_mesa.a8xx_runtime_unroll.test_pkgrel "$lock")
fi
if (( typed_ssbo )); then
    release=$(jq -er .arch_mesa.a8xx_typed_ssbo.test_pkgrel "$lock")
fi
curl -fsSL --retry 3 "https://codeload.github.com/archlinuxarm/PKGBUILDs/tar.gz/$commit" \
    -o "$work/arch-recipes.tar.gz"
printf '%s  %s\n' "$archive_hash" "$work/arch-recipes.tar.gz" | sha256sum --check --strict
mkdir "$work/mesa"
tar -xzf "$work/arch-recipes.tar.gz" -C "$work/mesa" --strip-components=3 \
    "PKGBUILDs-$commit/extra/mesa"
cd "$work/mesa"
printf '%s  PKGBUILD\n' "$recipe_hash" | sha256sum --check --strict

base=$(jq -er .arch_mesa.base_version "$lock")
pkgrel=${base##*-}
[[ $pkgrel =~ ^[1-9][0-9]*$ && $release =~ ^${pkgrel}\.[1-9][0-9]*$ ]]
grep -Fxq "pkgrel=$pkgrel" PKGBUILD
sed -i -e 's/^arch=(x86_64)$/arch=(aarch64)/' -e "s/^pkgrel=$pkgrel$/pkgrel=$release/" PKGBUILD
grep -Fxq 'arch=(aarch64)' PKGBUILD
grep -Fxq "pkgrel=$release" PKGBUILD
grep -Fxq 'build() {' PKGBUILD
sed -i 's|^    patch -Np1 <|    patch --batch --forward --fuzz=0 -Np1 <|' PKGBUILD
grep -Fq 'patch --batch --forward --fuzz=0 -Np1' PKGBUILD

# Keep the named dependency and require the exact pacman SONAME provider.
abi=$(jq -er '.arch_mesa.display_info_abi' "$lock")
[[ $abi =~ ^[1-9][0-9]*$ ]]
for driver in freedreno swrast; do
    sed -i "/^package_vulkan-$driver() {$/,/^}/s/^    libdisplay-info$/    libdisplay-info\\n    'libdisplay-info.so=$abi-64'/" PKGBUILD
done
test "$(grep -Fxc "    'libdisplay-info.so=$abi-64'" PKGBUILD)" -eq 2

# The upstream split-package function stages Vulkan outputs while packaging mesa.
# Retain the package order and take all smoke-test components from one build.
cat >> PKGBUILD <<'EOF'

pkgname=(mesa vulkan-freedreno vulkan-swrast vulkan-mesa-implicit-layers)
options+=(!debug)
EOF

append_patch() {
    local patch=$1 hash=$2 b2_hash
    printf '%s  %s\n' "$hash" "$patch" | sha256sum --check --strict
    b2_hash=$(b2sum "$patch")
    printf 'source+=(%q)\nsha256sums+=(%q)\nb2sums+=(%q)\n' \
        "$patch" "$hash" "${b2_hash%% *}" >> PKGBUILD
}

patches=$(jq -er '.arch_mesa.patches | to_entries[] | [.key,.value] | @tsv' "$lock")
while IFS=$'\t' read -r patch hash; do
    url="https://raw.githubusercontent.com/yzddmr6/onepluspad-2pro-mainline/$ubuntu_commit/packaging/mesa/patches/$patch"
    curl -fsSL --retry 3 "$url" -o "$patch"
    append_patch "$patch" "$hash"
done <<< "$patches"

shared=$(jq -er .arch_mesa.shared.commit "$lock")
patch=freedreno-explicit-sync.patch
curl -fsSL --retry 3 "https://raw.githubusercontent.com/yzddmr6/onepluspad-2pro-mainline/$shared/packaging/mesa/shared/mesa/$patch" -o "$patch"
append_patch "$patch" "$(jq -er .arch_mesa.shared.explicit_sync_sha256 "$lock")"

if (( runtime_unroll )); then
    patch=$(jq -er .arch_mesa.a8xx_runtime_unroll.patch "$lock")
    hash=$(jq -er .arch_mesa.a8xx_runtime_unroll.sha256 "$lock")
    cp -- "$project/patches/mesa/$patch" "$patch"
    append_patch "$patch" "$hash"

    sed -i '/^build() {$/a\  _test_runtime_unroll' PKGBUILD
    cat >> PKGBUILD <<'EOF'

_test_runtime_unroll() {
  meson setup build-nir-tests "mesa-$_pkgver" --buildtype=release \
    -Dbuild-tests=true -Db_ndebug=false -Dplatforms=[] \
    -Dgallium-drivers=softpipe -Dvulkan-drivers=[] \
    -Dglx=disabled -Degl=disabled -Dllvm=disabled
  GTEST_FILTER="${_erhai_ssbo_tests:-}nir_runtime_unroll_test.*:nir_loop_unroll_test.*" \
    meson test -C build-nir-tests --print-errorlogs --verbose nir_tests
}
EOF
fi
if (( typed_ssbo )); then
    patch=$(jq -er .arch_mesa.a8xx_typed_ssbo.patch "$lock")
    hash=$(jq -er .arch_mesa.a8xx_typed_ssbo.sha256 "$lock")
    cp -- "$project/patches/mesa/$patch" "$patch"
    append_patch "$patch" "$hash"
    patch=$(jq -er .arch_mesa.shared.word_reuse_patch "$lock")
    cp -- "$project/patches/mesa/$patch" "$patch"
    append_patch "$patch" "$(jq -er .arch_mesa.shared.word_reuse_sha256 "$lock")"
    printf "_erhai_ssbo_tests='nir_typed_ssbo_test.*:'\n" >> PKGBUILD
fi
bash -n PKGBUILD
cd "$work"
mv -T --no-clobber -- mesa "$destination"
test ! -d mesa
