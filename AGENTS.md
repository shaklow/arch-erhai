# Arch Erhai

Arch Linux ARM integration for the Chinese OnePlus Pad 2 Pro (erhai, OPD2413). The target uses Mu-Silicium UEFI, rEFInd and ARM64 UKIs alongside Android, with Denial and SDDM. Use the hardware support from yzddmr6's Ubuntu project and the UEFI reference from TheMojoMan's Omarchy project.

## Repositories and scope

- Put integration changes on `shaklow/arch-erhai:arch-erhai`. The fork's default branch contains the upstream Omarchy tree.
- The Ubuntu-based kernel candidate is `shaklow/linux-erhai:erhai/arch-7.2.15`. Keep the Omarchy `7.3.4` comparison candidate and its matching DTB available. Start with the locked inputs and stable bases in `sources.lock` and see the [kernel comparison](docs/kernel-comparison.md).
- The initial scope is source auditing and computer-based validation. Track the evidence in [the kernel comparison](docs/kernel-comparison.md), [the migration inventory](docs/package-migration.md) and [the hardware matrix](docs/hardware-matrix.md).
- The desktop image uses the [Denial profile](docs/desktop.md). Keep the minimal image and standalone device packages usable without the desktop. Preserve upstream notices and record the origins of reused code and firmware. Leave firmware subject to redistribution terms outside release artifacts until those terms are verified.
- Require explicit user authorization for physical partition changes, firmware flashing, data erasure and device reboot. Keep experimental UKIs in build output. Treat the OPD2413 firmware and boot path as unverified until the hardware matrix contains results from an actual device.

## Build and test

- Start with `python3 -m json.tool sources.lock >/dev/null` and `bash -n` for edited shell scripts.
- The initial 160-package rootfs was downloaded, checksum-verified and smoke-tested under QEMU user-mode emulation. The [verified ARM64 rootfs run](https://github.com/shaklow/arch-erhai/actions/runs/46400942149) rebuilt from the signed package closure, checked a file-backed ext4 image and built nine device packages. It installed `erhai-sensors` in the build chroot, checked its private library linkage and built `erhai-cover 0.7.0-2`. Build the sensor ROM package locally and follow the activation steps in [the migration inventory](docs/package-migration.md).
- The Denial profile passed the native ARM64 build, replay from 454 signed packages plus the project SDDM package, and the 5 GiB ext4 check. Its offscreen check covers the SDDM login view and Qt virtual keyboard loading. Use the separate desktop rootfs for device login tests. [Desktop artifacts and provisioning](docs/desktop.md#verified-arm64-artifacts)
- Use `scripts/audit-kernel.py <git-directory> <output-directory>` on a Git repository containing the locked tips and bases. Read its patch reports before proposing a port.
- Assemble the minimal rootfs on a native aarch64 Arch Linux ARM host using `sudo scripts/build-rootfs.sh /absolute/output-dir`. Use a signed package bundle for repeated package versions. Validate the resulting tarball with `scripts/verify-rootfs.py`.
- The [native Ubuntu candidate build](https://github.com/shaklow/arch-erhai/actions/runs/46362179845) exported the ARM64 Image, OPD2413 DTB, modules and external-module headers for `7.2.15-erhai-dev-arch-erhai`. It compiled an external module and checked its vermagic. The [package run](https://github.com/shaklow/arch-erhai/actions/runs/46395287504) assembled four pacman packages and verified that pacman refuses to remove a release with a visible UKI. See [UKI integration notes](docs/uki.md).
- Verify the local Omarchy boot patch and compressed ESP with `python3 scripts/verify-boot-reference.py BOOTPATCH ESP`. It uses `mtools` and checks the locked inputs and ARM64 EFI binaries before the [first-boot and recovery sequence](docs/hardware-matrix.md#first-boot-and-recovery-sequence).
- The [ARM64 Mesa run](https://github.com/shaklow/arch-erhai/actions/runs/46402172365) built and installed the four `1:26.3.1-3.1` test packages together. It verified surfaceless EGL, Freedreno ICD loading and llvmpipe enumeration. Extract the artifact's tar and verify `SHA256SUMS` before using the package set.
- The [ARM64 A8xx candidate run](https://github.com/shaklow/arch-erhai/actions/runs/46408989021) passed 37 focused NIR tests and built and installed the four `1:26.3.1-3.2` packages. Build its recipe with `scripts/stage-mesa.sh --a8xx-runtime-unroll BUILD_DIR`. Compare on-device compute output and performance against `1:26.3.1-3.1`.
- The ARM64 exact-width SSBO candidate `1:26.3.1-3.3` passed 42 focused NIR tests and the four-package pacman upgrade. Stage the recipe with `scripts/stage-mesa.sh --a8xx-typed-ssbo BUILD_DIR`. Extract the artifact's tar and check `SHA256SUMS` before using the packages. [ARM64 run](https://github.com/shaklow/arch-erhai/actions/runs/46416426562) · [Verified archive](https://github.com/shaklow/arch-erhai/actions/runs/46416426562/artifacts/15377958482)
- Record the exact command and outcome for each claimed verification. Distinguish source inspection, compilation, package assembly and physical-device results. Report the runner failure when a check is blocked.

## Handoff

1. Use the verified Ubuntu and Omarchy UKI assembly steps in the UKI guide. For physical A/B testing, use the same rootfs and keep each DTB matched to its own kernel. Use the verified early-boot firmware hook from the local package.
2. Port the device packages in the order in [the migration inventory](docs/package-migration.md). Keep the existing Android installation path out of automated builds.
3. Use the image's distro Mesa for the first Denial and SDDM login checks. Use [the Mesa audit](docs/mesa-audit.md#a8xx-exact-width-ssbo-candidate) to compare `3.1`, `3.2` and `3.3` on the same kernel when testing actual Adreno compute. Iris VA-API, AudioReach, the sensor stack and the UKI deployment transaction have offline build or transaction results. Their hardware checks remain open.
4. Fill in the OPD2413 results in [the hardware matrix](docs/hardware-matrix.md) once a device is available. Use measured results before promoting a kernel or releasing an installer.
