#!/usr/bin/env bash
# Fresh ext4 root for UniXNU. Never run Phonewave's Android installer.
set -euo pipefail
[[ ($# == 2 || $# == 3) && $EUID == 0 && $(uname -m) == aarch64 ]] || {
    echo "Usage on ARM64 Arch as root: $0 OUTPUT LOCAL_ERHAI_OVERRIDES_PACKAGE [X265_217_PACKAGE]" >&2
    exit 2
}
project=$(cd "$(dirname "$0")/.." && pwd)
profile=$project/profiles/phonewave
keys=$project/profiles/denial/repos
pkg=$(realpath -e "$2")
compat=
if [[ $# == 3 ]]; then compat=$(realpath -e "$3"); fi
mkdir -p "$1"
out=$(realpath "$1")
name=arch-erhai-phonewave-aarch64
work=$(mktemp -d "$out/.phonewave.XXXXXXXX")
cleanup() {
    if findmnt -rn -o TARGET | awk -v p="$work/" 'index($0,p)==1 {f=1} END{exit !f}'; then
        echo "Leaving active mounts under $work" >&2
        return
    fi
    rm -rf -- "$work"
}
trap cleanup EXIT
root=$work/root
mkdir "$root"
mirror=${ARCH_ERHAI_MIRROR:-https://mi.us.mirror.archlinuxarm.org}
[[ $mirror =~ ^https://[a-zA-Z0-9./:-]+$ ]]
cd "$work"
# Use the same upstream revision for the package lists and device files.
recipe=$project/packages/erhai-overrides/PKGBUILD
pin=$(sed -n 's/^_pin=//p' "$recipe")
sha=$(sed -n "s/^sha256sums=('\\([0-9a-f]*\\)'.*/\\1/p" "$recipe")
[[ $pin =~ ^[0-9a-f]{40}$ && $sha =~ ^[0-9a-f]{64}$ ]]
curl -fsSL --retry 3 "https://codeload.github.com/denialwm/phonewave/tar.gz/$pin" -o upstream.tar.gz
echo "$sha  upstream.tar.gz" | sha256sum --check
tar xzf upstream.tar.gz "phonewave-$pin/image/packages" "phonewave-$pin/image/rootfs/etc/pacman.d"
image=$work/phonewave-$pin/image
# The signed Erhai metapackage tracks current Phonewave dependencies.
# Preserve pinned explicit targets (including Denial's FFmpeg and BlueZ).
packages=(myarchrepo/libinput-erhai phonewave-image-erhai tuned-ppd mesa vulkan-freedreno vulkan-mesa-implicit-layers)
while read -r target; do
    case "$target" in
        denial-app-files|vector5|denial-app-browser) continue ;;
        libinput|libinput-erhai|phonewave-image|mesa-denial|vulkan-freedreno-denial|vulkan-panfrost-denial|vulkan-mesa-implicit-layers-denial) continue ;;
        *mesa*|*vulkan*|*panfrost*|*freedreno*|*turnip*) echo "Review graphics target: $target" >&2; exit 1 ;;
        *) packages+=("$target") ;;
    esac
done < <(grep -hvE '^\s*(#|$)' "$image"/packages/{base,phonewave})
mkdir -m700 keys
pacman-key --gpgdir "$work/keys" --init
pacman-key --gpgdir "$work/keys" --populate archlinuxarm
pacman-key --gpgdir "$work/keys" --add "$keys/denial.asc"
pacman-key --gpgdir "$work/keys" --lsign-key AE4108FA5E91E26BE0EE331E0F5B3AD16E023091
pacman-key --gpgdir "$work/keys" --add "$keys/myarchrepo.asc"
pacman-key --gpgdir "$work/keys" --lsign-key 38E378A8C6A8B675A7409D975E6CB40C1A5C6EF8
cat > build.conf <<CONF
[options]
Architecture = aarch64
GPGDir = $work/keys
SigLevel = Required DatabaseOptional
ParallelDownloads = 5
DisableSandbox
Include = $profile/noextract.conf
Include = $image/rootfs/etc/pacman.d/phonewave-noextract.conf
Include = $profile/myarchrepo.conf
Include = $image/rootfs/etc/pacman.d/denial.conf
CONF
for repo in core extra alarm aur; do
    printf '\n[%s]\nServer = %s/$arch/$repo\n' "$repo" "$mirror" >>build.conf
done
mkdir -p "$root/etc/systemd/system"
# Block Android slot writes before the initial package transaction.
ln -s /dev/null "$root/etc/systemd/system/slot-success.service"
pacstrap -GM -C "$work/build.conf" "$root" "${packages[@]}" python mkinitcpio \
    mpv gst-plugins-base gst-plugins-good gst-plugins-bad
printf '[options]\nArchitecture = aarch64\nLocalFileSigLevel = Optional\n' >local.conf
[[ $(pacman --config "$work/local.conf" -Qqp "$pkg") == erhai-overrides ]]
pacman --config "$work/local.conf" --root "$root" -U --noconfirm "$pkg"
# Denial FFmpeg 9.1-4 links ABI 217 while ALARM 4.4 supplies a newer ABI.
# Retire this bridge when the next upstream build resolves against stock x265.
if [[ ! -e $root/usr/lib/libx265.so.217 ]] &&
    readelf -d "$root"/usr/lib/libavcodec.so.* | grep -F 'Shared library: [libx265.so.217]' >/dev/null; then
    [[ -n $compat ]] || { echo "Build compat/x265-217 and supply its package as argument 3" >&2; exit 1; }
    [[ $(pacman --config "$work/local.conf" -Qqp "$compat") == erhai-x265-217 ]]
    pacman --config "$work/local.conf" --root "$root" -U --noconfirm "$compat"
fi
pacman --root "$root" -Dk
pacman --root "$root" -Q | LC_ALL=C sort > "$out/$name.packages.txt"
for required in libinput-erhai phonewave-image-erhai phonewave-system aleph2 tuned tuned-ppd mesa vulkan-freedreno vulkan-mesa-implicit-layers ffmpeg-denial; do
    grep -q "^$required " "$out/$name.packages.txt" || { echo "Missing $required" >&2; exit 1; }
done
if grep -E '^(denial-app-files|vector5|denial-app-browser|libinput|phonewave-image|mesa-denial|vulkan-.*-denial|vulkan-panfrost) ' "$out/$name.packages.txt"; then
    echo 'Unexpected optional app, input library, upstream metapackage or graphics dependency' >&2
    exit 1
fi
grep -E '^(libinput-erhai|phonewave-image-erhai|phonewave-system|mesa|vulkan-.*) ' "$out/$name.packages.txt"
# Exercise the installed TuneD parser and both power-source mappings offline.
chroot "$root" python3 - <<'PYTHON'
from pathlib import Path
from tuned.consts import PPD_CONFIG_FILE
from tuned.ppd.config import PPDConfig

class Installed:
    def profiles(self):
        return [p.parent.name for p in Path('/usr/lib/tuned/profiles').glob('*/tuned.conf')]

assert PPD_CONFIG_FILE == '/etc/tuned/ppd.conf'
config = PPDConfig('/usr/share/erhai/ppd.conf', Installed())
assert config.default_profile == 'balanced'
for battery in (True, False):
    for mode in ('power-saver', 'balanced', 'performance'):
        assert config.ppd_to_tuned.get(mode, battery) == 'erhai-' + mode
        assert config.tuned_to_ppd.get('erhai-' + mode, battery) == mode
PYTHON
chroot "$root" ffmpeg -hide_banner -decoders > "$work/decoders"
for codec in h264 hevc vp9 av1; do
    grep -qw "${codec}_v4l2m2m" "$work/decoders"
done
printf 'Server = %s/$arch/$repo\n' "$mirror" > "$root/etc/pacman.d/mirrorlist"
# The upstream hooks use /dev/fd and /dev/stdin after pacstrap unmounts them.
(
    mount -t proc proc "$root/proc"
    trap 'umount "$root/proc"' EXIT
    mount --bind /dev "$root/dev"
    trap 'umount "$root/dev"; umount "$root/proc"' EXIT
    chroot "$root" /usr/lib/phonewave-system/pacman-repos
    chroot "$root" /usr/lib/phonewave-system/pacman-noextract
    chroot "$root" /usr/lib/phonewave-system/setup-session
    chroot "$root" passwd -l root
)
install -m644 "$profile/myarchrepo.conf" "$profile/noextract.conf" "$root/etc/pacman.d/"
sed -i '/^Include = \/etc\/pacman.d\/denial.conf$/i Include = /etc/pacman.d/myarchrepo.conf
/^\[options\]$/a Include = /etc/pacman.d/noextract.conf' "$root/etc/pacman.conf"
# The upstream hooks exit early when their original Include lines are present.
install -Dm644 "$keys/myarchrepo.asc" "$root/usr/share/erhai/myarchrepo.asc"
install -Dm644 /dev/stdin "$root/etc/systemd/system/pacman-keyring.service.d/erhai.conf" <<'UNIT'
[Service]
ExecStartPost=/usr/bin/pacman-key --add /usr/share/erhai/myarchrepo.asc
ExecStartPost=/usr/bin/pacman-key --lsign-key 38E378A8C6A8B675A7409D975E6CB40C1A5C6EF8
UNIT
mapfile -t masks < "$profile/masks"
for unit in "${masks[@]}"; do
    systemctl --root="$root" disable "$unit" || true
    systemctl --root="$root" mask "$unit"
done
# Presets normally run via a hook which can be absent on initial install.
while read -r action unit; do
    [[ $action == enable ]] || continue
    grep -Fxq "$unit" "$profile/masks" && continue
    systemctl --root="$root" enable "$unit"
done < "$root/usr/lib/systemd/system-preset/50-phonewave.preset"
[[ $(systemctl --root="$root" is-enabled sshd.service) == enabled ]]
grep -Fxq "PasswordAuthentication no" "$root/etc/ssh/sshd_config.d/10-phone.conf"
# Check actual target units without starting services or touching the host.
generated=$(chroot "$root" mktemp -d)
chroot "$root" /usr/lib/systemd/system-generators/erhai-phonewave "$generated"
for link in multi-user.target.wants/hexagonrpcd@adsp.service \
            bluetooth.target.wants/accessory-pair.service sysinit.target.wants/ufs-boot-lpm.service; do
    [[ -L $root$generated/$link ]] || { echo "Missing Phonewave unit: $link" >&2; exit 1; }
done
chroot "$root" rm -r -- "$generated"
systemctl --root="$root" set-default multi-user.target
echo LANG=C.UTF-8 > "$root/etc/locale.conf"
echo arch-erhai > "$root/etc/hostname"
: > "$root/etc/machine-id"
rm -f "$root"/etc/ssh/ssh_host_* "$root"/var/lib/pacman/sync/* "$root"/var/cache/pacman/pkg/* "$root"/etc/pacman.conf.before-*
rm -rf "$root/etc/pacman.d/gnupg"
[[ $(chroot "$root" pacman-conf --repo-list | sed -n '1,3p') == $'myarchrepo\ndenial\ndenial-phone' ]]
for unit in "${masks[@]}"; do
    [[ $(readlink "$root/etc/systemd/system/$unit") == /dev/null ]]
done
[[ ! -e "$root/usr/bin/slot-success" && ! -e "$root/usr/lib/slot-success/qbootctl" ]]
tar -C "$root" --numeric-owner --acls --xattrs --xattrs-include='*' --format=pax -cf - . |
    zstd -T0 -q -o "$out/$name.tar.zst"
cd "$out"
sha256sum "$name.tar.zst" > "$name.sha256"
