# Arch Erhai

Arch Erhai brings Arch Linux ARM to the Chinese OnePlus Pad 2 Pro (`OPD2413`, `erhai`). This branch targets installations of Arch, Android and macOS using the UniXNU integration from upstream macOS `v0.7.0`. The Arch rootfs uses Arch Linux ARM's official Mesa packages, with a minimal profile and an optional Denial desktop.

## Installation and status

Arch now tracks Denial Mobile’s [linux-perpetua](https://github.com/denialwm/linux-perpetua) for Erhai. The first candidate is `7.3.7-perpetua-erhai-1`. The kernel, matching DTB, initramfs and command line stay on ext4. Keep the previous installation as fallback until hardware acceptance. [Kernel notes and checks](docs/perpetua.md) · [UniXNU installation](docs/unixnu.md)

Native ARM64 builds and offline package checks passed. Booting all three systems, handing off the display and switching systems still need testing on OPD2413. The fresh triple-boot layout repartitions storage and erases Android user data. Back up the device before following the installation guide. [Hardware acceptance matrix](docs/hardware-matrix.md)

## CI artifacts

The native ARM64 workflow builds the minimal rootfs, rebuilds it from the exported signed package set, checks a file-backed ext4 image and builds nine device packages, including AudioReach, Iris VA-API and the opt-in sensor stack. [Rootfs and device packages](https://github.com/shaklow/arch-erhai/actions/runs/46400942149)

The previous Ubuntu build passed the [ARM64 checks](https://github.com/shaklow/arch-erhai/actions/runs/47632855144). Perpetua still requires native compilation, packaging and hardware validation. Check the installed release before selecting a kernel. [Signed ARM64 packages](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)

The ARM64 Mesa baseline `1:26.3.1-3.1`, A8xx runtime-unroll candidate `1:26.3.1-3.2` and A8xx exact-width SSBO candidate `1:26.3.1-3.3` passed a pacman upgrade and offline EGL and Vulkan checks. Each archive contains its four related packages and their SHA-256 checksums. [Mesa baseline](https://github.com/shaklow/arch-erhai/actions/runs/46402172365/artifacts/15370279128) · [Runtime-unroll candidate](https://github.com/shaklow/arch-erhai/actions/runs/46408989021/artifacts/15374976676) · [Exact-width SSBO candidate](https://github.com/shaklow/arch-erhai/actions/runs/46416426562/artifacts/15377958482) · [Build details](docs/mesa-audit.md)

### Archived UKI/rEFInd installation

The UKI/rEFInd source and recovery instructions are preserved at `archive-uki-refind`. The 7.2.15 packages remain available as release downloads for existing installations. The active pacman index tracks UniXNU. [Legacy source](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind) · [Legacy recovery](https://github.com/shaklow/arch-erhai/blob/archive-uki-refind/docs/uki.md) · [Legacy ARM64 packages](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)

Successful ARM64 runs on `arch-erhai-unixnu` publish verified input archives, which `my-arch-repo` signs and indexes. The `linux-erhai` and `linux-erhai-headers` selectors track the current kernel. [Publishing workflow](https://github.com/shaklow/arch-erhai/actions/workflows/publish-unixnu.yml)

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

For an offline ext4 image, run `sudo scripts/build-image.sh dist/arch-erhai-minimal-aarch64.tar.zst dist/arch-erhai.ext4 2G`. It runs a read-only filesystem check on the new image. Device identity and proposed partition UUIDs can be inspected with `installer/erhai-plan`.

## Denial desktop

The ARM64 desktop image boots Denial `0.7.0` with the mobile shell, the SDDM touch greeter and `erhai-steinerd`. Supply the tablet's stock sensor configuration and calibration locally before testing rotation and automatic brightness. The native workflow verified the signed package replay, the offscreen SDDM greeter and the ext4 image. [Rootfs](https://github.com/shaklow/arch-erhai/actions/runs/48720628253/artifacts/16489358811) · [5 GiB ext4 image](https://github.com/shaklow/arch-erhai/actions/runs/48720628253/artifacts/16489743445) · [Build and provisioning](docs/desktop.md)

## Development

- [Repository instructions and handoff](AGENTS.md)
- [Upstream sources](docs/upstream-sources.md)
- [Kernel comparison](docs/kernel-comparison.md)
- [Package migration inventory](docs/package-migration.md)
- [Hardware acceptance matrix](docs/hardware-matrix.md)
