# Arch Erhai

[Kernel series and migration guide](docs/kernel-series.md). Install `linux-erhai` by default. The main repository also provides `linux-erhai-lts` with Denial charging as a fallback. Both use the same Perpetua baseline.

Arch Erhai brings Arch Linux ARM to the Chinese OnePlus Pad 2 Pro (OPD2413) via UniXNU v0.15.0. The default desktop follows Denial Mobile with Phonewave services and graphics. A minimal Arch profile is also available.

Source builds include the [Omokage picker](firmware/omokage/README.md) with the artwork by Rella, brush selection, [Chinese lettering](firmware/omokage/chinese.png) and touch support. Install Pillow on the build host. Use `ERHAI_PICKER=stock` to keep the original cards.

## Installation and status

- [Arch only](docs/unixnu-linux.md) boots directly into Arch. Hold a volume key during startup for the kernel menu or Fastboot. Stock firmware partitions remain in place.
- [Android + Arch](docs/unixnu-dual.md) uses the experimental stock-only installer. It builds the boot components without a macOS system image. Arch is the default.
- [Arch + macOS](docs/unixnu.md) uses `linux-macos` with the patched installer. It keeps a 16 GiB userdata placeholder by default and omits Android from Stage 0 and the menu.
- [Android + Arch + macOS](docs/unixnu.md) uses the [patched UniXNU installer](scripts/prepare-unixnu.sh) for both installation and macOS updates. macOS is the default.

For fresh OPD2413 installs with macOS, the [experimental tablet installer](docs/unixnu.md#平板端自动安装) downloads and deploys Arch automatically. **Clean installation erases all data.** Existing v0.13.x installations should use the computer updater.

Arch tracks Denial Mobile’s [linux-perpetua](https://github.com/denialwm/linux-perpetua) for Erhai. Each series has its own kernel, DTB, initramfs and command line on ext4. Updates replace that series in place. Install another series for a separate recovery kernel.

New installs share one ext4 partition across Arch, applications and home directories. The 60 GiB base image expands offline before flashing. Updates preserve existing split layouts. On unified triple-boot systems, use the patched installer for every macOS update. [Offline installation, upgrade and recovery checks](https://github.com/shaklow/arch-erhai/actions/runs/49190225622)

Hardware acceptance is pending. All four installation paths repartition storage and erase Android user data. Back up the device before following the installation guide. [Hardware matrix](docs/hardware-matrix.md) · [Pad 2 Pro and Pad 3 comparison](docs/erhai-variants.md)

Phonewave provides [opt-in s2idle and lid controls](docs/desktop.md#erhai-suspend) for hardware testing. It includes optional [charging controls](docs/desktop.md#charging-on-opd2413) for pause, SuperVOOC bypass and battery limits. The default kernel uses [Ubuntu fast charging with Denial PLC](docs/charging.md) for C.34 QBG. Check the gauge before upgrading.
Install optional diagnostics with `sudo pacman -Syu --needed erhai-tools`. Images omit this package. Run [erhai-power](docs/power.md) for a read-only snapshot or [erhai-video status](docs/video.md) to inspect video support.
Denial FFmpeg stays on V4L2. [Optional Iris VA support](docs/video.md#optional-iris-va-support) adds GStreamer playback and H.264 and HEVC encoder checks.

## CI artifacts

The minimal workflow verifies the signed Arch package replay and publishes erhai-overrides for Phonewave through the existing signed device feed.

The [ARM64 workflow](https://github.com/shaklow/arch-erhai/actions/workflows/build-kernel.yml) builds both kernel series and checks the package pairs, menu and uninstall guards. Use the [signed ARM64 packages](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64) and the [migration guide](docs/kernel-series.md). Device testing is pending.

### Historical Mesa experiments

New Phonewave images use [Arch Linux ARM Mesa and Turnip](docs/desktop.md#erhai-graphics). The [signed ARM64 Mesa packages](docs/mesa-audit.md) track ALARM releases with the Erhai Adreno fixes. Place myarchrepo before extra to prefer those packages. The earlier ARM64 Mesa baseline `1:26.3.1-3.1`, A8xx runtime-unroll candidate `1:26.3.1-3.2` and A8xx exact-width SSBO candidate `1:26.3.1-3.3` passed a pacman upgrade and offline EGL and Vulkan checks. Each archive contains its four related packages and their SHA-256 checksums. [Mesa baseline](https://github.com/shaklow/arch-erhai/actions/runs/46402172365/artifacts/15370279128) · [Runtime-unroll candidate](https://github.com/shaklow/arch-erhai/actions/runs/46408989021/artifacts/15374976676) · [Exact-width SSBO candidate](https://github.com/shaklow/arch-erhai/actions/runs/46416426562/artifacts/15377958482) · [Build details](docs/mesa-audit.md)

### Archived UKI/rEFInd installation

The UKI/rEFInd source and recovery instructions are preserved at `archive-uki-refind`. The 7.2.15 packages remain available as release downloads for existing installations. The active pacman index tracks UniXNU. [Legacy source](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind) · [Legacy recovery](https://github.com/shaklow/arch-erhai/blob/archive-uki-refind/docs/uki.md) · [Legacy ARM64 packages](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)

### Current UniXNU packages

Successful ARM64 runs on `arch-erhai-unixnu` publish verified input archives, which `my-arch-repo` signs and indexes. This branch uses fixed-name kernel and header packages. Its CI artifacts stay outside production. [Publishing workflow](https://github.com/shaklow/arch-erhai/actions/workflows/publish-unixnu.yml)

**From v0.13.x**, back up and use the [patched computer updater](docs/unixnu.md#增量升级-macos-和-unixnu) with a matching bundle to preserve macOS Data and Arch. Tablet reinstall erases macOS data. Use `erhai-boot-switch >= 0.14.0` with the new NVRAM boot guard. Arch package updates alone do not upgrade UniXNU.

## Upstream updates

[Track Perpetua for Erhai](https://github.com/shaklow/arch-erhai/actions/workflows/sync-ubuntu-upstream.yml) checks the Denial kernel branch daily. It validates candidate updates on ARM64 before opening a PR for review. Use the preview input to inspect the proposed changes.

## Build the minimal root filesystem

On an aarch64 Arch Linux ARM build host with `arch-install-scripts`, Python 3, GNU tar and zstd, initialize the Arch Linux ARM package keyring and run:

```sh
sudo scripts/build-rootfs.sh "$PWD/dist"
scripts/verify-rootfs.py "$PWD/dist/arch-erhai-minimal-aarch64.tar.zst"
```

The output includes the rootfs, installed package versions and its SHA-256. The rootfs is a desktop-independent userspace. Set up the Arch account and boot files on the mounted test image. [UniXNU provisioning](docs/unixnu.md)

Use `--export-packages` during an online build to save the signed dependency closure. Use `--package-dir /path/to/signed-packages` to install from a complete archived dependency closure. The bootstrap keyring must trust the package signers. A live mirror can change package versions between builds.

For a small filesystem smoke test only, run `sudo scripts/build-image.sh dist/arch-erhai-minimal-aarch64.tar.zst dist/arch-erhai.ext4 2G`. It runs a read-only filesystem check on the new image. For installation, follow [the 60 GiB base image procedure](docs/unixnu.md#准备-arch-根文件系统) with the PARTUUID from the selected installer. The legacy planner cannot supply the UUID of a new installation.

## Denial desktop

Use a fresh [Phonewave image](docs/desktop.md). Denial provides the first-user wizard, session, device services and applications. The full signed [denial-phone] feed replaces the three-package mirror. Keep the older SDDM profile isolated. [UniXNU setup](docs/unixnu.md)

## Development

- [Repository instructions and handoff](AGENTS.md)
- [Upstream sources](docs/upstream-sources.md)
- [Kernel comparison](docs/kernel-comparison.md)
- [Package migration inventory](docs/package-migration.md)
- [Hardware acceptance matrix](docs/hardware-matrix.md)
