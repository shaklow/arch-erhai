#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
    echo "Usage: $0 NEW_RECIPE_DIRECTORY" >&2
    exit 2
fi

lock=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/sources.lock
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
curl -fsSL --retry 3 "https://codeload.github.com/archlinuxarm/PKGBUILDs/tar.gz/$commit" \
    -o "$work/arch-recipes.tar.gz"
printf '%s  %s\n' "$archive_hash" "$work/arch-recipes.tar.gz" | sha256sum --check --strict
mkdir "$work/mesa"
tar -xzf "$work/arch-recipes.tar.gz" -C "$work/mesa" --strip-components=3 \
    "PKGBUILDs-$commit/extra/mesa"
cd "$work/mesa"
printf '%s  PKGBUILD\n' "$recipe_hash" | sha256sum --check --strict

sed -i -e 's/^arch=(x86_64)$/arch=(aarch64)/' -e "s/^pkgrel=3$/pkgrel=$release/" PKGBUILD

# The upstream split-package function stages Vulkan outputs while packaging mesa.
# Retain the package order and take all smoke-test components from one build.
cat >> PKGBUILD <<'EOF'

pkgname=(mesa vulkan-freedreno vulkan-swrast vulkan-mesa-implicit-layers)
options+=(!debug)
EOF

patches=$(jq -er '.arch_mesa.patches | to_entries[] | [.key,.value] | @tsv' "$lock")
while IFS=$'\t' read -r patch hash; do
    url="https://raw.githubusercontent.com/yzddmr6/onepluspad-2pro-mainline/$ubuntu_commit/packaging/mesa/patches/$patch"
    curl -fsSL --retry 3 "$url" -o "$patch"
    printf '%s  %s\n' "$hash" "$patch" | sha256sum --check --strict
    b2_hash=$(b2sum "$patch")
    printf 'source+=(%q)\nsha256sums+=(%q)\nb2sums+=(%q)\n' \
        "$patch" "$hash" "${b2_hash%% *}" >> PKGBUILD
done <<< "$patches"
bash -n PKGBUILD
cd "$work"
mv -T --no-clobber -- mesa "$destination"
test ! -d mesa
