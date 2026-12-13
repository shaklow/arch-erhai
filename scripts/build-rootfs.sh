#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo "Usage: $0 OUTPUT_DIRECTORY [--profile denial --sddm-package ARCHIVE [--sensor-packages DIRECTORY] [--denial-packages DIRECTORY]] [--package-dir DIRECTORY | --export-packages]" >&2
    exit 2
}

[[ $# -ge 1 ]] || usage
output=$1
shift
profile=minimal
sddm_package=
sensor_packages=
denial_packages=
package_dir=
export_packages=false
while (( $# )); do
    case $1 in
        --profile)
            [[ $# -ge 2 && $2 =~ ^(minimal|denial)$ ]] || usage
            profile=$2
            shift 2
            ;;
        --sddm-package)
            [[ $# -ge 2 && -n $2 ]] || usage
            sddm_package=$2
            shift 2
            ;;
        --sensor-packages)
            [[ $# -ge 2 && -d $2 ]] || usage
            sensor_packages=$2
            shift 2
            ;;
        --denial-packages)
            [[ $# -ge 2 && -d $2 ]] || usage
            denial_packages=$2
            shift 2
            ;;
        --package-dir)
            [[ $# -ge 2 && -n $2 ]] || usage
            package_dir=$2
            shift 2
            ;;
        --export-packages)
            export_packages=true
            shift
            ;;
        *) usage ;;
    esac
done
[[ -z $package_dir || ($export_packages == false && -z $denial_packages) ]] || usage
[[ ($profile == denial && -f $sddm_package) || ($profile == minimal && -z $sddm_package && -z $sensor_packages && -z $denial_packages) ]] || usage
if [[ $(uname -m) != aarch64 || $EUID != 0 ]]; then
    echo "Run as root on an aarch64 Arch Linux ARM build host." >&2
    exit 1
fi
for tool in pacstrap pacman pacman-key systemctl tar zstd; do
    command -v "$tool" >/dev/null
done

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -p -- "$output"
output=$(realpath -- "$output")
if $export_packages && [[ -e $output/package-bundle ]]; then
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
keyring=/etc/pacman.d/gnupg/
if [[ $profile == denial ]]; then
    sddm_package=$(realpath -e -- "$sddm_package")
    printf '[options]\nArchitecture = aarch64\nLocalFileSigLevel = Never\n' > "$work/local.conf"
    if [[ $(pacman --config "$work/local.conf" -Qqp -- "$sddm_package") != erhai-sddm ]]; then
        echo "Expected the project-built erhai-sddm package." >&2
        exit 1
    fi
    local_packages=("$sddm_package")
    local_names=(erhai-sddm)
    if [[ -n $sensor_packages ]]; then
        sensor_packages=$(realpath -e -- "$sensor_packages")
        shopt -s nullglob
        for name in erhai-sensors erhai-steinerd; do
            candidates=("$sensor_packages/$name-"*.pkg.tar.{zst,xz})
            if [[ ${#candidates[@]} != 1 ]] ||
               [[ $(pacman --config "$work/local.conf" -Qqp -- "${candidates[0]}") != "$name" ]]; then
                echo "Expected one project-built $name package in $sensor_packages." >&2
                exit 1
            fi
            local_packages+=("${candidates[0]}")
            local_names+=("$name")
        done
        # Resolve the sensor packages' Arch dependencies through the signed
        # transaction and keep them in the exported replay bundle.
        packages+=(dbus gawk iio-sensor-proxy libgudev libqmi polkit protobuf-c python)
    fi
    keyring=$work/gnupg
    install -d -m 0700 "$keyring"
    if [[ -n $package_dir ]]; then
        denial_dir=$(realpath -e -- "$package_dir")
        "$project/scripts/fetch-denial-packages.sh" --verify "$denial_dir"
    else
        denial_dir=$work/denial
        if [[ -n $denial_packages ]]; then
            "$project/scripts/fetch-denial-packages.sh" --copy "$denial_packages" "$denial_dir"
        else
            "$project/scripts/fetch-denial-packages.sh" "$denial_dir"
        fi
    fi
    pacman-key --gpgdir "$keyring" --init
    pacman-key --gpgdir "$keyring" --populate archlinuxarm
    pacman-key --gpgdir "$keyring" --add "$denial_dir/denial-repo-key.asc"
    pacman-key --gpgdir "$keyring" --lsign-key "$(jq -er .denial.repo_key_fingerprint "$project/sources.lock")"
    mapfile -t desktop_packages < "$project/profiles/denial/packages.list"
    packages+=("${desktop_packages[@]}")
fi
cat > "$work/pacman.conf" <<PACMAN
[options]
Architecture = aarch64
GPGDir = $keyring
SigLevel = Required DatabaseOptional
LocalFileSigLevel = Required
PACMAN

if [[ -n $package_dir ]]; then
    package_dir=$(realpath -e -- "$package_dir")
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
    if [[ $profile == denial ]]; then
        repo-add --include-sigs "$denial_dir/denial.db.tar.gz" "$denial_dir"/*.pkg.tar.zst
        denial_url=$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).as_uri())' "$denial_dir")
        printf '\n[denial]\nServer = %s\n' "$denial_url" >> "$work/pacman.conf"
    fi
    for repo in core extra alarm aur; do
        printf '\n[%s]\nServer = %s/$arch/$repo\n' "$repo" "$mirror" >> "$work/pacman.conf"
    done
    pacstrap -GM -C "$work/pacman.conf" "$root" "${packages[@]}"
    if $export_packages; then
        "$project/scripts/export-rootfs-packages.py" "$root" "$work/package-bundle"
        if [[ $profile == denial ]]; then
            cp -- "$denial_dir/denial-repo-key.asc" "$work/package-bundle/"
        fi
    fi
fi

if [[ $profile == denial ]]; then
    # Ship only public keys. The target initializes its own keyring at provisioning.
    install -Dm644 -t "$root/usr/share/erhai/repos" "$project"/profiles/denial/repos/{enable.sh,denial.asc,myarchrepo.asc}
    # Apply the local project packages after the signed Arch/Denial transaction.
    pacman --config "$work/local.conf" --root "$root" -U --noconfirm -- "${local_packages[@]}"
    packages+=("${local_names[@]}")
    sed -i 's/^# DENIAL_SHELL_PROFILE=mobile$/DENIAL_SHELL_PROFILE=mobile/' "$root/etc/denial/session.conf"
    if [[ -n $sensor_packages ]]; then
        install -Dm644 "$root/usr/share/erhai/steinerd-top" "$root/etc/erhai/steinerd-top"
    fi
    systemctl --root="$root" enable sddm.service
    systemctl --root="$root" set-default graphical.target
    "$project/scripts/verify-desktop.sh" "$root"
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

name=arch-erhai-$profile-aarch64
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
