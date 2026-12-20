# Denial Mobile on UniXNU

Use a fresh rootfs. The previous SDDM image has different audio, FastRPC, sensor and login packages. Adding the phone repository to that installation can replace Mesa, FFmpeg and BlueZ while leaving incompatible services active. Keep a backup of the previous root and its matching boot set. Do not use Phonewave's Android flasher or a stock boot.img with this layout.

## Verified ARM64 artifacts

[Development run 49717037177](https://github.com/shaklow/arch-erhai/actions/runs/49717037177) built [the Phonewave rootfs](https://github.com/shaklow/arch-erhai/actions/runs/49717037177/artifacts/16963026002) with Denial 0.7.3. The archive and 12 GiB ext4 checks passed. Follow [kernel series provisioning](kernel-series.md) to add the matching boot packages and `erhai-firmware`.

[The first build](https://github.com/shaklow/arch-erhai/actions/runs/49716087525) failed because ffmpeg-denial 9.1-4 still linked libx265.so.217 after Arch Linux ARM moved to x265 4.4. The [compatibility recipe](../compat/x265-217/PKGBUILD) builds a separate versioned shared library from the pinned 4.3 source. The image builder installs it only when libavcodec needs that ABI and it is missing. The normal x265 package stays installed. After an upstream FFmpeg refresh, check the required SONAME with `readelf -d /usr/lib/libavcodec.so` before removing the compatibility package. Decoder enumeration still requires physical playback tests.

[ARM64 run 49076838410](https://github.com/shaklow/arch-erhai/actions/runs/49076838410) produced the [first rootfs archive](https://github.com/shaklow/arch-erhai/actions/runs/49076838410/artifacts/16659933504). The ZIP SHA-256 is `3d54e5a48fd33fb1841bff1b74f1bb62e9ea8a942bdc7fba92dc63a7a8571298`. The run installed 456 upstream packages including Denial 0.7.1 and one project package. The pacman database check, rootfs verification and 12 GiB test ext4 check passed. The workflow masks sshd.socket even where that unit is absent. The separately [signed package](https://github.com/shaklow/my-arch-repo/actions/runs/49077062122) is `erhai-overrides 1-1`. The [updated Phonewave build](https://github.com/shaklow/arch-erhai/actions/runs/49086469613) includes erhai-overrides 1-6. The [Perpetua kernel](perpetua.md) is available separately through the signed repository.

For later builds select a successful [desktop workflow](https://github.com/shaklow/arch-erhai/actions/workflows/build-desktop.yml?query=branch%3Aarch-erhai-unixnu) that produced `arch-erhai-phonewave-aarch64`. Extract the archive and run `sha256sum -c arch-erhai-phonewave-aarch64.sha256`. Check the included package manifest. The compressed root filesystem still needs the matching Perpetua kernel, UniXNU boot tools and signed `erhai-firmware`. Follow [provisioning](unixnu.md). Desktop verification covers userspace and a file-backed test image only.

The 12 GiB image below is a build check. For installation, use the [60 GiB base image](unixnu.md#准备-arch-根文件系统) and the PARTUUID from your chosen installer.

See [Iris video decoding](video.md) for the Phonewave player packages, browser checks and frame comparison.

## Build

Use a native aarch64 Arch Linux ARM environment with a populated Arch keyring, arch-install-scripts, base-devel, Python, alsa-utils, m4, cmake, curl and zstd. In a clean checkout, use an empty output directory.

```sh
scripts/build-packages.sh dist/local-packages erhai-overrides
build=$(mktemp -d)
cp compat/x265-217/PKGBUILD "$build/"
dest="$PWD/dist/local-packages"
(cd "$build" && PKGDEST="$dest" makepkg --clean --noconfirm)
sudo scripts/build-phonewave.sh dist dist/local-packages/erhai-overrides-*.pkg.tar.* dist/local-packages/erhai-x265-217-*.pkg.tar.*
scripts/verify-rootfs.py dist/arch-erhai-phonewave-aarch64.tar.zst --profile phonewave
sudo scripts/build-image.sh dist/arch-erhai-phonewave-aarch64.tar.zst dist/test.ext4 12G --profile phonewave
```

[Phonewave](https://github.com/denialwm/phonewave/tree/1165f504b58ba2c082a862ae7be33c68d2255c5c/image) supplies the package lists, NoExtract policy, signed packages, service presets and first-user setup. The [integration recipe](../packages/erhai-overrides/PKGBUILD) pins the source archive and hash for the lists and board files. The package versions come from the live signed repositories. Record the manifest with each build. A rebuild can resolve newer versions.

The `erhai-overrides 1-7` generator passes Erhai’s `phone.conf` to Phonewave for every kernel series. Check `systemctl status hexagonrpcd@adsp.service hexagonrpcd-stock-sensors@adsp.service ufs-boot-lpm.service` after reboot and check `accessory-pair.service` with Bluetooth enabled. Upgrade the overrides with the Phonewave packages to keep the Android slot override active.

## Rolling updates

Order is myarchrepo, denial, denial-phone, then Arch Linux ARM. The upstream pacman hooks recognize their original Include lines. The project repository supplies the versioned kernel, boot tools, erhai-overrides and erhai-session-switch. The project tracks phonewave-image through phonewave-image-erhai. Denial maintains phonewave-system, the session, Bluetooth, audio routing, scheduling and applications. Install the [kernel selector packages](unixnu.md#更新内核与回退) after provisioning so `sudo pacman -Syu` can pull new release-specific kernels. Review pacnew files and check `erhai-boot status` before restarting after a kernel upgrade. The public firmware package loads DSP files from the local modem partition. There is no per-package phone mirror.

## Session switching

`erhai-session-switch` provides `erhai-session` to switch between the Denial and Umbriel sessions on tty1 without manually stopping and starting their services:

```sh
erhai-session status
sudo erhai-session umbriel      # switch and make Umbriel the boot default
sudo erhai-session denial       # switch and make Denial the boot default
sudo erhai-session toggle
sudo erhai-session -t umbriel   # temporary switch; boot default unchanged
sudo erhai-session -t denial
sudo erhai-session -t toggle
```

A temporary switch uses the `-temp` helper instance and does not change `denial.service` or `umbriel-session.service` enablement. A persistent switch enables the selected session and disables the other. When the requested session is already active, the command reports that state and exits without stopping, restarting or killing services; persistent mode only updates the boot default. The helper runs as a detached systemd unit so stopping the current graphical session does not terminate an in-progress switch. Install the [signed package](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64) with `sudo pacman -Syu erhai-session-switch`.

## Erhai graphics

New images use the signed [phonewave-image-erhai metapackage](https://github.com/shaklow/my-arch-repo/tree/main/packaging/phonewave-image-erhai) and Arch Linux ARM Mesa, Turnip and implicit layers. The metapackage provides phonewave-image for phonewave-system. The repository checks upstream every six hours and preserves other dependencies. Mali Panfrost is omitted on Adreno. Existing installations opt in.

For an existing tablet already running official Mesa with a locally modified phonewave-image, run the following in a TTY. Accept removal of the old metapackage. If pacman proposes removing phonewave-system or the desktop, cancel and inspect the transaction.

```sh
sudo pacman -Syu myarchrepo/phonewave-image-erhai mesa vulkan-freedreno vulkan-mesa-implicit-layers
pacman -Dk
pacman -Q phonewave-image-erhai phonewave-system mesa vulkan-freedreno vulkan-mesa-implicit-layers
```

If migrating from the four Denial graphics packages, add `vulkan-panfrost` to the same transaction to replace the old driver and allow switching the shared implicit layers. An existing official vulkan-panfrost can stay installed. Remove it with `sudo pacman -R vulkan-panfrost` only if unused and unrequired. Never skip dependency checks. Restart the session after driver changes. Future upgrades use `sudo pacman -Syu`. To return to Denial, install `denial-phone/phonewave-image` and the four corresponding `-denial` packages together with `sudo pacman -Syu`.

## Board integration and acceptance

- Keep /usr/lib/modules on ext4. Mask slot-success, flashed and tail package installers, and duplicate RTC correction. NoExtract omits the Android slot writer. The first user is created through denial.service. SSH stays masked. Upstream disables sleep and uses lid close to lock. The [s2idle test profiles](#erhai-suspend) require explicit activation and hardware validation.
- Use the official OnePlus-Pad3 topology and alsa-ucm-phonewave via aliases for the OPD2413 card name. Test speakers at low volume, microphones, USB-C headphones and DP. Avoid installing legacy erhai-audio.
- The official hexagonrpcd helper reads Android super and persist for sensor data. On EFI it uses the reported Android slot, falling back to _a if unspecified, and tries the other slot if necessary. When both slots contain valid data, set /etc/erhai/android-slot to the known Android slot (_a or _b) before use. Check erhai-dsp.service and the sensor journal on-device. No stock files enter the image. The steinerd service sees the upstream +x hint for the running kernel. Check rotation, touch and pen together.
- The official accessory-pair daemon may pair docked Bluetooth hardware automatically. Check keyboard, stylus, battery statistics, charging and idle temperature. Confirm all installed systems still boot. Phonewave starts denial.service without display-manager.service. After verifying the Arch login and root partition, run `sudo boot-switch clear-attempts` and verify the zero mailbox with `sudo boot-switch dump`.

## Charging on OPD2413

For the [Ubuntu charging candidate](charging.md), use erhai-overrides 1-3 or later. Its PLC eligibility, thermal response and low-SOC behaviour differ. The following table describes the default Perpetua kernel.

Phonewave with `erhai-overrides 1-2` adds an optional command-line policy. Run `erhai-charge` to read the USB type, SC8547 session, battery state, threshold and signed battery power. Voltage times current estimates net battery power. A positive reading means the battery is gaining charge. USB type does not identify every adapter protocol.

| Command | Requested policy |
|---|---|
| `sudo erhai-charge pause` | Select Standard, wait up to five seconds for the SuperVOOC session to go offline, then request inhibit-charge. USB input stays available. |
| `sudo erhai-charge plc` | Allow Fast with inhibit-charge. Perpetua can use pump bypass under load with a compatible adapter. Surplus current may still charge the pack. |
| `sudo erhai-charge standard` | Allow battery charging with SuperVOOC disabled. Firmware-managed charging can still negotiate higher voltage. |
| `sudo erhai-charge auto` | Restore Fast and automatic charging and forget the saved mode. |
| `sudo erhai-charge limit 80` | Set an independent end threshold from 20 to 100 percent. The kernel controls hysteresis. |
| `sudo erhai-charge limit 100` | Clear the saved limit and return full-charge control to firmware. |

The pause policy follows [Ubuntu's pump exit strategy](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/power/supply/erhai_pps.c#L1319-L1326) through [Perpetua's charge_types interface](https://github.com/denialwm/linux-perpetua/blob/3f760a0959937f11f4a8e52587633eee51fa2f71/drivers/power/supply/sc8547_svooc.c#L1979-L2011). It preserves firmware protections and the kernel's low-battery override. Under heavy load the pack may discharge. Check actual battery current over time. A successful command verifies the requested settings only. No new PPS, UFCS or wattage profile is enabled.

The boot service restores explicit settings from `/var/lib/erhai-charge` and retries while drivers initialize. Without saved settings it skips startup. Driver policy handles cable changes. Other desktop controls can change the live policy. Use one controller at a time. Inspect `journalctl -b -u erhai-charge.service` for restore failures. Run both reset commands above to return to defaults. Verify [board variants](erhai-variants.md) before fast-charge testing.

## Erhai suspend

Phonewave with `erhai-overrides 1-4` ships a disabled-by-default test policy. Run `erhai-sleep status` to see the selected profile and kernel sleep states. The profile describes the links on disk. Other drop-ins, inhibitors and the running session can affect actual behaviour.

| Command | Effect after a reboot |
|---|---|
| `sudo erhai-sleep manual` | Allow manual s2idle. Keep the upstream lid policy. |
| `sudo erhai-sleep enable` | Also request suspend on battery lid close, lock on external power, and ignore the lid when logind detects a dock or external display. |
| `sudo erhai-sleep disable` | Remove the Erhai links and return to the upstream defaults. |

The tool never suspends the tablet, restarts logind or reboots it. Reboot after changing profiles to load the lid policy consistently. The sleep configuration can affect manual requests immediately. The only managed links are `/etc/systemd/sleep.conf.d/90-erhai.conf` and `/etc/systemd/logind.conf.d/90-erhai.conf`. Local files at either path are preserved. Disable before uninstalling the package.

Start with manual on a charged tablet, save work, disconnect power, and check `systemd-inhibit --list`. Test `systemctl suspend` and power-key wake with a recovery path available. Verify the lock screen and peripherals before enabling lid suspend. Neither profile enables hibernation, changes idle timeouts or modifies the power key. A desktop holding the low-level lid inhibitor owns the lid action. An external-power lock does not guarantee continued fast charging. Follow the [hardware matrix](hardware-matrix.md#cover-suspend-and-charging-baseline).
