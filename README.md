# Arch Erhai

This test branch builds an opt-in [Linux 7.4.0-rc2 kernel](docs/kernel-7.4-rc2.md) for OPD2413. The rootfs and official Mesa packages come from the existing desktop build. Get the release-specific kernel packages from Actions.

Arch Linux ARM for the Chinese OnePlus Pad 2 Pro (OPD2413 / erhai). This branch contains the initial source audit and build integration. The device boot path, Android coexistence and desktop setup still require acceptance testing.

## CI artifacts

The native ARM64 workflow builds the minimal rootfs, rebuilds it from the exported signed package set, checks a file-backed ext4 image and builds nine device packages, including AudioReach, Iris VA-API and the opt-in sensor stack. [Rootfs and device packages](https://github.com/shaklow/arch-erhai/actions/runs/46400942149)

The kernel workflow exports the Image, device tree, modules and matching external-module headers. The packaging workflow builds the release-specific pacman packages and verifies that pacman protects the kernel while its UKI is visible. [Kernel and headers](https://github.com/shaklow/arch-erhai/actions/runs/46362179845) · [Kernel packages](https://github.com/shaklow/arch-erhai/actions/runs/46395287504)

The ARM64 Mesa baseline `1:26.3.1-3.1`, A8xx runtime-unroll candidate `1:26.3.1-3.2` and A8xx exact-width SSBO candidate `1:26.3.1-3.3` passed a pacman upgrade and offline EGL and Vulkan checks. Each archive contains its four related packages and their SHA-256 checksums. [Mesa baseline](https://github.com/shaklow/arch-erhai/actions/runs/46402172365/artifacts/15370279128) · [Runtime-unroll candidate](https://github.com/shaklow/arch-erhai/actions/runs/46408989021/artifacts/15374976676) · [Exact-width SSBO candidate](https://github.com/shaklow/arch-erhai/actions/runs/46416426562/artifacts/15377958482) · [Build details](docs/mesa-audit.md)

Successful device, kernel and Mesa builds on `arch-erhai` publish their package archives as pre-releases. The kernel build calls the packaging workflow after assembling the kernel and matching DTB. After publishing, the workflow dispatches `my-arch-repo` to verify and sign newer packages. Advance `pkgver` or `pkgrel` when changing package contents. Mesa is imported into the optional testing repository. Firmware and per-device calibration are prepared locally. [Signed software repository](https://github.com/shaklow/my-arch-repo)

Set the `ERHAI_REPO_DISPATCH_TOKEN` repository Actions secret here. Use a GitHub fine-grained token owned by `shaklow`, limited to `my-arch-repo` with repository permission **Actions: Read and write**. Renew it before expiration. If dispatch fails after an archive is published, run **Build and Release Pacman Repo** in `my-arch-repo` with `erhai_only` selected to import it. [Actions secret settings](https://github.com/shaklow/arch-erhai/settings/secrets/actions) · [Run the importer](https://github.com/shaklow/my-arch-repo/actions/workflows/build.yml)

If Mesa passed the ARM64 build and package checks but the archive could not be published, run **Build Erhai Mesa test packages** on `arch-erhai` and enter the original Actions run ID in `reuse_run_id`. The release manifest records the source build run and commit, even when the publication tag points at a later branch tip. [Mesa workflow](https://github.com/shaklow/arch-erhai/actions/workflows/build-mesa.yml)

## Build the minimal root filesystem

On an aarch64 Arch Linux ARM build host with `arch-install-scripts`, Python 3, GNU tar and zstd, initialize the Arch Linux ARM package keyring and run:

```sh
sudo scripts/build-rootfs.sh "$PWD/dist"
scripts/verify-rootfs.py "$PWD/dist/arch-erhai-minimal-aarch64.tar.zst"
```

The output includes the rootfs, installed package versions and its SHA-256. The rootfs is a generic, desktop-independent userspace for later Erhai builds. Its account setup happens offline on the target filesystem. See [UKI integration and provisioning](docs/uki.md).

Use `--export-packages` during an online build to save the signed dependency closure. Use `--package-dir /path/to/signed-packages` to install from a complete archived dependency closure. The bootstrap keyring must trust the package signers. A live mirror can change package versions between builds.

For an offline ext4 image, run `sudo scripts/build-image.sh dist/arch-erhai-minimal-aarch64.tar.zst dist/arch-erhai.ext4 2G`. It runs a read-only filesystem check on the new image. Device identity and proposed partition UUIDs can be inspected with `installer/erhai-plan`.

## Denial desktop

Use `--profile denial` to build the ARM64 desktop rootfs with Denial, SDDM and its touch keyboard. The native workflow verified SDDM offscreen, replayed the signed package set and checked the file-backed ext4 image. [Rootfs](https://github.com/shaklow/arch-erhai/actions/runs/46530016174/artifacts/15431542461) · [5 GiB ext4 image](https://github.com/shaklow/arch-erhai/actions/runs/46530016174/artifacts/15431801864) · [Build and provisioning](docs/desktop.md)

## Development

- [Repository instructions and handoff](AGENTS.md)
- [Upstream sources](docs/upstream-sources.md)
- [Kernel comparison](docs/kernel-comparison.md)
- [Package migration inventory](docs/package-migration.md)
- [Hardware acceptance matrix](docs/hardware-matrix.md)
