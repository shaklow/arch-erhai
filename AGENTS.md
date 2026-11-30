# Arch Erhai

Arch Linux ARM integration for the Chinese OnePlus Pad 2 Pro (erhai, OPD2413). The target uses Mu-Silicium UEFI, rEFInd and ARM64 UKIs alongside Android, with Denial and SDDM. Use the hardware support from yzddmr6's Ubuntu project and the UEFI reference from TheMojoMan's Omarchy project.

## Repositories and scope

- Put integration changes on `shaklow/arch-erhai:arch-erhai`. The fork's default branch contains the upstream Omarchy tree.
- The kernel candidate is `shaklow/linux-erhai:erhai/arch-7.2.15`. Keep upstream histories distinct. Start with the exact commits and stable bases in `sources.lock`.
- The initial scope is source auditing and computer-based validation. Track the evidence in [the kernel comparison](docs/kernel-comparison.md), [the migration inventory](docs/package-migration.md) and [the hardware matrix](docs/hardware-matrix.md).
- Desktop image assembly is deferred by the user. Continue kernel, boot, installer and standalone device integration. Keep device packages independent of the desktop. Preserve upstream notices and record the origins of reused code and firmware. Leave firmware subject to redistribution terms outside release artifacts until those terms are verified.
- Require explicit user authorization for physical partition changes, firmware flashing, data erasure and device reboot. Keep experimental UKIs in build output. Treat the OPD2413 firmware and boot path as unverified until the hardware matrix contains results from an actual device.

## Build and test

- Start with `python3 -m json.tool sources.lock >/dev/null` and `bash -n` for edited shell scripts.
- The first native ARM64 rootfs run succeeded. Its 160-package artifact was downloaded, checksum-verified and smoke-tested under QEMU user-mode emulation. The [full ARM64 CI run](https://github.com/shaklow/arch-erhai/actions/runs/46361198129) also rebuilt from the signed package closure, checked the ext4 image and built the five initial configuration packages.
- Use `scripts/audit-kernel.py <git-directory> <output-directory>` on a Git repository containing the locked tips and bases. Read its patch reports before proposing a port.
- Assemble the minimal rootfs on a native aarch64 Arch Linux ARM host using `sudo scripts/build-rootfs.sh /absolute/output-dir`. Use a signed package bundle for repeated package versions. Validate the resulting tarball with `scripts/verify-rootfs.py`.
- The [Ubuntu candidate build](https://github.com/shaklow/arch-erhai/actions/runs/46357411604) completed with release `7.2.15-erhai-dev-arch-erhai`. The downloaded archive contains the ARM64 Image, the OPD2413 DTB and 1,256 modules. Build it with `scripts/build-kernel.sh <linux-checkout> <output-dir>`. On a non-ARM host, set `CROSS_COMPILE` to a matching ARM64 toolchain prefix. See [UKI integration notes](docs/uki.md).
- Record the exact command and outcome for each claimed verification. Distinguish source inspection, compilation, package assembly and physical-device results. Report the runner failure when a check is blocked.

## Handoff

1. Use the verified Ubuntu and Omarchy UKI assembly steps in the UKI guide. For physical A/B testing, use the same rootfs and keep each DTB matched to its own kernel. Use the verified early-boot firmware hook from the local package.
2. Port the device packages in the order in [the migration inventory](docs/package-migration.md). Keep the existing Android installation path out of automated builds.
3. Continue Mesa, sensors and video packaging. The standalone UKI deployment transaction is ready for later device testing. Leave Denial image assembly paused.
4. Fill in the OPD2413 results in [the hardware matrix](docs/hardware-matrix.md) once a device is available. Use measured results before promoting a kernel or releasing an installer.
