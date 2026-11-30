#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo "Usage: $0 OUTPUT_DIRECTORY [--package-dir DIRECTORY | --export-packages]" >&2
    exit 2
}

[[ $# == 1 || ($# == 2 && $2 == --export-packages) || ($# == 3 && $2 == --package-dir) ]] || usage
if [[ $(uname -m) != aarch64 || $EUID != 0 ]]; then
    echo "Run as root on an aarch64 Arch Linux ARM build host." >&2
    exit 1
fi
for tool in pacstrap pacman pacman-key systemctl tar zstd; do
    command -v "$tool" >/dev/null
done

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -p -- "$1"
output=$(realpath -- "$1")
if [[ ${2-} == --export-packages && -e $output/package-bundle ]]; then
    echo "Use an output directory without an existing package-bundle." >&2
    exit 1
fi
work=$(mktemp -d "$output/.rootfs.XXXXXXXX")
cleanup() {
    if mountpoint -q "$work/root" || findmnt -rn -o TARGET | awk -v p="$work/root/" 'index($0,p)==1 {found=1} END {exit !found}'; then
        printf 'Unmount filesystems under %s before cleaning up.\n' "$work/root" >&2
        return
    fi
    rm -rf -- "$work"
}
trap cleanup EXIT
mkdir -- "$work/root"
root=$work/root
mirror=${ARCH_ERHAI_MIRROR:-https://mi.us.mirror.archlinuxarm.org}
[[ $mirror =~ ^https://[a-zA-Z0-9./:-]+$ ]] || usage

mapfile -t packages < "$project/profiles/minimal/packages.list"
cat > "$work/pacman.conf" <<PACMAN
[options]
Architecture = aarch64
GPGDir = /etc/pacman.d/gnupg/
SigLevel = Required DatabaseOptional
LocalFileSigLevel = Required
PACMAN

if [[ $# == 3 ]]; then
    package_dir=$(realpath -- "$3")
    shopt -s nullglob
    archives=("$package_dir"/*.pkg.tar.zst "$package_dir"/*.pkg.tar.xz)
    if (( ${#archives[@]} == 0 )); then
        echo "No package archives found in $package_dir." >&2
        exit 1
    fi
    for archive in "${archives[@]}"; do
        [[ -s $archive.sig ]] || { echo "Missing detached signature for $archive" >&2; exit 1; }
    done
    if [[ -f $package_dir/SHA256SUMS ]]; then
        (cd -- "$package_dir" && sha256sum --check SHA256SUMS)
    fi
    pacstrap -GMU -C "$work/pacman.conf" "$root" "${archives[@]}"
else
    for repo in core extra alarm aur; do
        printf '\n[%s]\nServer = %s/$arch/$repo\n' "$repo" "$mirror" >> "$work/pacman.conf"
    done
    pacstrap -GM -C "$work/pacman.conf" "$root" "${packages[@]}"
    if [[ ${2-} == --export-packages ]]; then
        "$project/scripts/export-rootfs-packages.py" "$root" "$work/package-bundle"
    fi
fi

for package in "${packages[@]}"; do
    pacman --root "$root" -Q "$package" >/dev/null
done
mapfile -t installed < <(pacman --root "$root" -Qq)
pacman --root "$root" -Q | LC_ALL=C sort > "$work/packages.txt"
pacman --root "$root" -D --asdeps "${installed[@]}" >/dev/null
pacman --root "$root" -D --asexplicit "${packages[@]}" >/dev/null
pacman --root "$root" -Dk >/dev/null

printf 'Server = %s/$arch/$repo\n' "$mirror" > "$root/etc/pacman.d/mirrorlist"
systemctl --root="$root" enable NetworkManager.service
printf 'arch-erhai\n' > "$root/etc/hostname"
: > "$root/etc/machine-id"
chroot "$root" passwd --lock root
rm -f -- "$root/var/log/pacman.log"
mkdir -p -- "$root/var/lib/pacman/sync"
find "$root/var/cache/pacman/pkg" "$root/var/lib/pacman/sync" -mindepth 1 -maxdepth 1 -type f -delete

name=arch-erhai-minimal-aarch64
tar --directory="$root" --sort=name --numeric-owner --acls --xattrs \
    --xattrs-include='*' --format=pax --pax-option=delete=atime,delete=ctime \
    -cf - . | zstd -q -T0 -o "$work/$name.tar.zst"
(
    cd -- "$work"
    sha256sum "$name.tar.zst" > "$name.sha256"
)
mv -- "$work/packages.txt" "$output/$name.packages.txt"
mv -- "$work/$name.tar.zst" "$work/$name.sha256" "$output/"
if [[ -d $work/package-bundle ]]; then
    mv -T -- "$work/package-bundle" "$output/package-bundle"
fi
