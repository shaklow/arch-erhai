# Denial Mobile on UniXNU

Use a fresh rootfs. The previous SDDM image has different audio, FastRPC, sensor and login packages. Adding the phone repository to that installation can replace Mesa, FFmpeg and BlueZ while leaving incompatible services active. Keep a backup of the previous root and its matching boot set. Do not use Phonewave's Android flasher or a stock boot.img with this layout.

## Verified ARM64 artifacts

[ARM64 run 49076838410](https://github.com/shaklow/arch-erhai/actions/runs/49076838410) produced the [first rootfs archive](https://github.com/shaklow/arch-erhai/actions/runs/49076838410/artifacts/16659933504). The ZIP SHA-256 is `3d54e5a48fd33fb1841bff1b74f1bb62e9ea8a942bdc7fba92dc63a7a8571298`. The run installed 456 upstream packages including Denial 0.7.1 and one project package. The pacman database check, rootfs verification and 12 GiB test ext4 check passed. The workflow masks sshd.socket even where that unit is absent. The separately [signed package](https://github.com/shaklow/my-arch-repo/actions/runs/49077062122) is `erhai-overrides 1-1`. The kernel selector still pointed to 7.4.0rc2 at migration. Wait for native Perpetua validation before flashing.

For later builds select a successful [desktop workflow](https://github.com/shaklow/arch-erhai/actions/workflows/build-desktop.yml?query=branch%3Aarch-erhai-unixnu) that produced `arch-erhai-phonewave-aarch64`. Extract the archive and run `sha256sum -c arch-erhai-phonewave-aarch64.sha256`. Check the included package manifest. The compressed root filesystem still needs the matching Perpetua kernel, UniXNU boot tools and local OPD2413 firmware. Follow [provisioning](unixnu.md). Desktop verification covers userspace and a file-backed test image only.

## Build

Use a native aarch64 Arch Linux ARM environment with a populated Arch keyring, arch-install-scripts, base-devel, Python, alsa-utils, m4, curl and zstd. In a clean checkout, use an empty output directory.

```sh
scripts/build-packages.sh dist/local-packages erhai-overrides
sudo scripts/build-phonewave.sh dist dist/local-packages/erhai-overrides-*.pkg.tar.*
scripts/verify-rootfs.py dist/arch-erhai-phonewave-aarch64.tar.zst --profile phonewave
sudo scripts/build-image.sh dist/arch-erhai-phonewave-aarch64.tar.zst dist/test.ext4 12G --profile phonewave
```

[Phonewave](https://github.com/denialwm/phonewave/tree/7fc169f5ae505829e17e30a3c6b4b44147abbb69/image) supplies the package lists, NoExtract policy, signed packages, service presets and first-user setup. The [integration recipe](../packages/erhai-overrides/PKGBUILD) pins the source archive and hash for the lists and board files. The package versions come from the live signed repositories. Record the manifest with each build. A rebuild can resolve newer versions.

## Rolling updates

Order is myarchrepo, denial, denial-phone, then Arch Linux ARM. The upstream pacman hooks recognize their original Include lines. The project repository supplies the versioned kernel, boot tools and erhai-overrides. Upstream maintains phonewave-system, phonewave-image, the session, Mesa, Bluetooth, audio routing, scheduling and applications. Run `sudo pacman -Syu` after provisioning. Review pacnew files and check `erhai-boot status` before restarting after a kernel upgrade. The local firmware stays private. There is no per-package phone mirror.

## Board integration and acceptance

- Keep /usr/lib/modules on ext4. Mask slot-success, flashed and tail package installers, and duplicate RTC correction. NoExtract omits the Android slot writer. The first user is created through denial.service. SSH stays masked. Upstream disables sleep and uses lid close to lock. Do not claim suspend support.
- Use the official OnePlus-Pad3 topology and alsa-ucm-phonewave via aliases for the OPD2413 card name. Test speakers at low volume, microphones, USB-C headphones and DP. Avoid installing legacy erhai-audio.
- The official hexagonrpcd helper reads Android super and persist for sensor data. On EFI it uses the reported Android slot, falling back to _a if unspecified, and tries the other slot if necessary. When both slots contain valid data, set /etc/erhai/android-slot to the known Android slot (_a or _b) before use. Check the sensor journal on-device. No stock files enter the image. The steinerd service sees the upstream +x hint for the running kernel. Check rotation, touch and pen together.
- The official accessory-pair daemon may pair docked Bluetooth hardware automatically. Check keyboard, stylus, battery statistics, charging and idle temperature. Confirm Android and macOS still boot and the SDAM2 mailbox is unchanged by Phonewave.
