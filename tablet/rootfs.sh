#!/bin/bash
set -euo pipefail
[[ $(uname -m) == aarch64 && $EUID == 0 ]]
mkdir payload
root=$(mktemp -d)
scripts/build-image.sh desktop/arch-erhai-phonewave-aarch64.tar.zst tablet.ext4 12G --profile phonewave
mount -o loop tablet.ext4 "$root"
trap 'umount -R "$root"' EXIT
for name in proc sys dev; do mount --rbind "/$name" "$root/$name"; done
mount -t tmpfs tmpfs "$root/run"
cp -a "$root/etc/resolv.conf" "$root/run/resolver" || true
cp -L --remove-destination /etc/resolv.conf "$root/etc/resolv.conf"
chroot "$root" bash -eu <<'INNER'
pacman-key --init
pacman-key --populate archlinuxarm
pacman-key --add /usr/share/erhai/myarchrepo.asc /usr/share/phonewave-system/denial-repo-key.asc
pacman-key --lsign-key 38E378A8C6A8B675A7409D975E6CB40C1A5C6EF8 AE4108FA5E91E26BE0EE331E0F5B3AD16E023091
pacman -Syu --noconfirm --needed linux-erhai erhai-firmware erhai-boot 'erhai-boot-switch>=0.14.0' python mkinitcpio systemd-ukify
pacman -Q linux-erhai erhai-firmware erhai-boot erhai-boot-switch
# Older verified desktop archives masked both units. Apply the current image default.
systemctl --root=/ unmask sshd.service sshd.socket
systemctl --root=/ enable sshd.service
release=$(cat /usr/lib/erhai/series/linux-erhai)
ERHAI_MODULE_ROOT=/ /usr/lib/erhai/uki/build-initramfs.sh "/usr/lib/erhai/kernels/$release" /run/arch.initramfs --with-firmware
gpgconf --homedir /etc/pacman.d/gnupg --kill all
rm -rf /etc/pacman.d/gnupg /var/cache/pacman/pkg/* /var/lib/pacman/sync/* /etc/ssh/ssh_host_* /var/lib/systemd/random-seed
: > /etc/machine-id
INNER
rm -f "$root/etc/resolv.conf"
cp -a "$root/run/resolver" "$root/etc/resolv.conf" || touch "$root/etc/resolv.conf"
release=$(cat "$root/usr/lib/erhai/series/linux-erhai")
mkdir shim
printf '#!/bin/bash\nexec chroot %q lsinitcpio /run/arch.initramfs\n' "$root" > shim/lsinitcpio
chmod +x shim/lsinitcpio
export PATH="$PWD/shim:$PATH"
tool=(packages/erhai-boot/erhai-boot --root "$root")
"${tool[@]}" configure-unixnu 22222222-3333-4444-8555-666666666666
"${tool[@]}" publish-split "$release" "$root/run/arch.initramfs"
"${tool[@]}" status
grep -rl '22222222-3333-4444-8555-666666666666' "$root/boot" "$root/etc/erhai"
for name in proc sys dev run; do umount -R "$root/$name"; done
tar -C "$root" --numeric-owner --xattrs --xattrs-include='*' --acls -cf - . | zstd -T0 -8 | split -b 768M -d - payload/root.zst.
(cd payload; sha256sum root.zst.* > SHA256SUMS; cat SHA256SUMS; cat root.zst.* | zstd -t)
