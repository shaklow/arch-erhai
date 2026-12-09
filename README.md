# Arch Erhai

Arch Erhai brings Arch Linux ARM to the Chinese OnePlus Pad 2 Pro (`OPD2413`, `erhai`). This branch targets installations of Arch, Android and macOS using the UniXNU integration from upstream macOS `v0.7.0`. The Arch rootfs uses Arch Linux ARM's official Mesa packages, with a minimal profile and an optional Denial desktop.

## Installation and status

Arch builds one kernel from the shared `linux-sm8750` source pinned by Ubuntu Erhai v1.0.2. The current Arch build is `7.4.0-rc2-erhai-dev-arch-erhai-v102`. Arch packages its own kernel, modules and initramfs and puts the kernel, initramfs, matched device tree and command line on the ext4 Linux root. Both Arch menu entries initially point to that build. The fallback can select a different kernel after a later update. [Kernel notes](docs/kernel-7.4-rc2.md) · [UniXNU installation and rollback](docs/unixnu.md)

Native ARM64 builds and offline package checks passed. Booting all three systems, handing off the display and switching systems still need testing on OPD2413. The fresh triple-boot layout repartitions storage and erases Android user data. Back up the device before following the installation guide. [Hardware acceptance matrix](docs/hardware-matrix.md)

## CI artifacts

The native ARM64 workflow builds the minimal rootfs, rebuilds it from the exported signed package set, checks a file-backed ext4 image and builds nine device packages, including AudioReach, Iris VA-API and the opt-in sensor stack. [Rootfs and device packages](https://github.com/shaklow/arch-erhai/actions/runs/46400942149)

The native ARM64 kernel workflow verified BTF and an external module build against the packaged headers. The UniXNU packaging workflow checks both split-file entries, pacman's removal guard, the installed-system inventory and the SDAM2 protocol. The `v0.7.0` installation uses the existing ARM64 archive with `erhai-boot-switch-0.6.3-1`. The graphical picker comes from upstream's updated `UniXNU.efi`. [Kernel verification](https://github.com/shaklow/arch-erhai/actions/runs/47632855144) · [ARM64 packages](https://github.com/shaklow/arch-erhai/actions/runs/48056114081/artifacts/16166191165)

The ARM64 Mesa baseline `1:26.3.1-3.1`, A8xx runtime-unroll candidate `1:26.3.1-3.2` and A8xx exact-width SSBO candidate `1:26.3.1-3.3` passed a pacman upgrade and offline EGL and Vulkan checks. Each archive contains its four related packages and their SHA-256 checksums. [Mesa baseline](https://github.com/shaklow/arch-erhai/actions/runs/46402172365/artifacts/15370279128) · [Runtime-unroll candidate](https://github.com/shaklow/arch-erhai/actions/runs/46408989021/artifacts/15374976676) · [Exact-width SSBO candidate](https://github.com/shaklow/arch-erhai/actions/runs/46416426562/artifacts/15377958482) · [Build details](docs/mesa-audit.md)

### Signed package publication

Successful device, kernel and Mesa builds on `arch-erhai` publish their package archives as pre-releases. The kernel build calls the packaging workflow after assembling the kernel and matching DTB. After publishing, the workflow dispatches `my-arch-repo` to verify and sign newer packages. Advance `pkgver` or `pkgrel` when changing package contents. Mesa is imported into the optional testing repository. Firmware and per-device calibration are prepared locally. [Signed software repository](https://github.com/shaklow/my-arch-repo)

Set the `ERHAI_REPO_DISPATCH_TOKEN` repository Actions secret here. Use a GitHub fine-grained token owned by `shaklow`, limited to `my-arch-repo` with repository permission **Actions: Read and write**. Renew it before expiration. If dispatch fails after an archive is published, run **Build and Release Pacman Repo** in `my-arch-repo` with `erhai_only` selected to import it. [Actions secret settings](https://github.com/shaklow/arch-erhai/settings/secrets/actions) · [Run the importer](https://github.com/shaklow/my-arch-repo/actions/workflows/build.yml)

If Mesa passed the ARM64 build and package checks but the archive could not be published, run **Build Erhai Mesa test packages** on `arch-erhai` and enter the original Actions run ID in `reuse_run_id`. The release manifest records the source build run and commit, even when the publication tag points at a later branch tip. [Mesa workflow](https://github.com/shaklow/arch-erhai/actions/workflows/build-mesa.yml)

## Ubuntu upstream updates

**Track Ubuntu Erhai releases** checks for a newer official release every day from the GitHub default branch. For a newer release it pins the kernel commit and local firmware manifest together, runs the native ARM64 build and UniXNU package checks, and opens a PR against `codex/arch-erhai-unixnu` after they pass. Maintainers review the PR. Use **Run workflow** with `preview` enabled to check for updates without writing a branch. [Workflow and run history](https://github.com/shaklow/arch-erhai/actions/workflows/sync-ubuntu-upstream.yml) · [Source pins](sources.lock)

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

Use `--profile denial` to build the ARM64 desktop rootfs with Denial, SDDM and its touch keyboard. The native workflow verified SDDM offscreen, replayed the signed package set and checked the file-backed ext4 image. [Rootfs](https://github.com/shaklow/arch-erhai/actions/runs/46530016174/artifacts/15431542461) · [5 GiB ext4 image](https://github.com/shaklow/arch-erhai/actions/runs/46530016174/artifacts/15431801864) · [Build and provisioning](docs/desktop.md)

## Development

- [Repository instructions and handoff](AGENTS.md)
- [Upstream sources](docs/upstream-sources.md)
- [Kernel comparison](docs/kernel-comparison.md)
- [Package migration inventory](docs/package-migration.md)
- [Hardware acceptance matrix](docs/hardware-matrix.md)
