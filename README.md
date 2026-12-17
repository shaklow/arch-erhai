# Arch Erhai

> **实验分支：路线 A（Mu-Silicium + 原版 rEFInd），仅限离线验证。** [实验说明、复现与回退](experimental/refind-mu/README.md)。Android + Arch 不依赖 macOS 或 UniXNU。下文为原多内核分支说明，不能用来部署本实验。

**Development branch** — [Kernel series and recovery](docs/kernel-series.md). Use matching packages from this branch. The production repository still ships the earlier boot manager.

Arch Erhai brings Arch Linux ARM to the Chinese OnePlus Pad 2 Pro (OPD2413) via UniXNU v0.11.1. The default desktop follows Denial Mobile with Phonewave services and graphics. A minimal Arch profile is also available.

## Installation and status

- [Arch only](docs/unixnu-linux.md) boots directly into Arch. Hold a volume key during startup for the fallback kernel or Fastboot. Stock firmware partitions remain in place.
- [Android + Arch](docs/unixnu-dual.md) uses the experimental stock-only installer. It builds the boot components without a macOS system image. Arch is the default.
- [Android + Arch + macOS](docs/unixnu.md) uses the [patched UniXNU installer](scripts/prepare-unixnu.sh) for both installation and macOS updates. macOS is the default.

Arch now tracks Denial Mobile’s [linux-perpetua](https://github.com/denialwm/linux-perpetua) for Erhai. The signed release is `7.3.7-perpetua-erhai-3`. The kernel, matching DTB, initramfs and command line stay on ext4. This branch replaces a series in place. Installing another series enables the Arch Advanced submenu. [Kernel notes and checks](docs/perpetua.md) · [UniXNU installation](docs/unixnu.md)

New installs share one ext4 partition across Arch, applications and home directories. The 60 GiB base image expands offline before flashing. Updates preserve existing split layouts. On unified triple-boot systems, use the patched installer for every macOS update. [Offline installation, upgrade and recovery checks](https://github.com/shaklow/arch-erhai/actions/runs/49190225622)

Hardware acceptance is pending. All three installation paths repartition storage and erase Android user data. Back up the device before following the installation guide. [Hardware matrix](docs/hardware-matrix.md) · [Pad 2 Pro and Pad 3 comparison](docs/erhai-variants.md)

Phonewave provides [opt-in s2idle and lid controls](docs/desktop.md#erhai-suspend) for hardware testing. It includes optional [charging controls](docs/desktop.md#charging-on-opd2413) for pause, SuperVOOC bypass and battery limits. The [Ubuntu charging and Denial PLC candidate](docs/charging.md) has a separate build and requires hardware validation.
Install optional diagnostics with `sudo pacman -Syu --needed erhai-tools`. Images omit this package. Run [erhai-power](docs/power.md) for a read-only snapshot or [erhai-video status](docs/video.md) to inspect video support.
Denial FFmpeg stays on V4L2. [Optional Iris VA support](docs/video.md#optional-iris-va-support) adds GStreamer playback and H.264 and HEVC encoder checks.

## CI artifacts

The minimal workflow verifies the signed Arch package replay and publishes erhai-overrides for Phonewave through the existing signed device feed.

Perpetua passed the [native ARM64 build](https://github.com/shaklow/arch-erhai/actions/runs/49453958054/job/152234136465) and [UniXNU package checks](https://github.com/shaklow/arch-erhai/actions/runs/49453958054/job/152243617104). The [signed index](https://github.com/shaklow/my-arch-repo/actions/runs/49457121096) selects `1:7.3.7-3`. Physical boot and device validation are pending. Check the installed release before selecting a kernel. [Signed ARM64 packages](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)

### Historical Mesa experiments

Phonewave uses `mesa-denial`. The ARM64 Mesa baseline `1:26.3.1-3.1`, A8xx runtime-unroll candidate `1:26.3.1-3.2` and A8xx exact-width SSBO candidate `1:26.3.1-3.3` passed a pacman upgrade and offline EGL and Vulkan checks. Each archive contains its four related packages and their SHA-256 checksums. [Mesa baseline](https://github.com/shaklow/arch-erhai/actions/runs/46402172365/artifacts/15370279128) · [Runtime-unroll candidate](https://github.com/shaklow/arch-erhai/actions/runs/46408989021/artifacts/15374976676) · [Exact-width SSBO candidate](https://github.com/shaklow/arch-erhai/actions/runs/46416426562/artifacts/15377958482) · [Build details](docs/mesa-audit.md)

### Archived UKI/rEFInd installation

The UKI/rEFInd source and recovery instructions are preserved at `archive-uki-refind`. The 7.2.15 packages remain available as release downloads for existing installations. The active pacman index tracks UniXNU. [Legacy source](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind) · [Legacy recovery](https://github.com/shaklow/arch-erhai/blob/archive-uki-refind/docs/uki.md) · [Legacy ARM64 packages](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)

### Current UniXNU packages

Successful ARM64 runs on `arch-erhai-unixnu` publish verified input archives, which `my-arch-repo` signs and indexes. This branch uses fixed-name kernel and header packages. Its CI artifacts stay outside production. [Publishing workflow](https://github.com/shaklow/arch-erhai/actions/workflows/publish-unixnu.yml)

## Upstream updates

[Track Perpetua and Erhai firmware](https://github.com/shaklow/arch-erhai/actions/workflows/sync-ubuntu-upstream.yml) checks the Denial kernel branch and Ubuntu firmware releases daily. It validates candidate updates on ARM64 before opening a PR for review. Use the preview input to inspect the proposed changes.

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
