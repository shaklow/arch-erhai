# Arch Erhai

Arch Linux ARM for OPD2413. Use Phonewave userspace, Denial linux-perpetua and signed erhai-firmware with UniXNU. Keep the minimal profile independent.

## Repositories and scope

- Source builds stage [Omokage](firmware/omokage/README.md) through scripts/stage-series.py. Preserve artwork attribution, stock and prebuilt paths, and the picker hit-test geometry. Test both layout and ABI with the host renderer and tests/check-series-firmware.sh.

- Maintain both kernel series on `arch-erhai-unixnu`. The signer runs on `shaklow/my-arch-repo:main`. Publish linux-erhai and linux-erhai-lts with matching headers to the main ARM64 database. The optional linux-erhai-testing pair is testing-only. Use the gpu_testing dispatch input or include the literal [gpu-testing] in a kernel push message to build all three. Replay packaging with the same input. Testing currently uses primary pkgrel + 1 with an isolated module suffix. Advance the offset on independent trials. The shared-CTL trial replaces the previous frequency patch. Run tests/dpu/check.sh on the patched dpu_encoder.c. See docs/gpu-trial.md. See [series management](docs/kernel-series.md).
- The default branch runs `sync-ubuntu-upstream.yml`. Keep both workflow copies aligned. The script tracks Perpetua. Maintain the public Denial Erhai firmware recipe in shaklow/my-arch-repo:pkgs/erhai-firmware. Never include modem partitions, ROM or calibration in it. Preview with `python3 scripts/sync-ubuntu-upstream.py`. Review updates after native checks. Preserve the package epoch in .PKGINFO. The artifact upload escapes its colon as `_epoch_` and my-arch-repo decodes it for version comparisons. Rotate the module release on each kernel change.
- The macOS layouts are `linux-macos` (Arch + macOS without Android) and `android-linux-macos` from the pinned upstream macOS `v0.14.0`. Run scripts/prepare-unixnu.sh into a new directory and use the patched installer for updates and to provision Stage 0, ESP and `macos_nvram`. Build Arch Advanced from patched source. scripts/prepare-unixnu.sh --prebuilt keeps stock firmware and fixed entries. From v0.13.x use the patched host updater, never tablet reinstall for data preservation. Test test_tablet.py too. Keep installer.img and release assets from the same patched build. Validate GUARD_B64 from macos_nvram with boot-switch >= 0.14.0, not the SDAM mailbox. Keep the four Arch boot files on the `linux_rootfs` ext4 filesystem. `linux` is the canonical one-shot PMIC SDAM2 mailbox ID and supplies Arch's installed-system detection. Keep the recovery paths as hard links. The picker turns linux-fallback into Arch Advanced for multiple series. Follow [UniXNU provisioning](docs/unixnu.md) and review upstream update behavior whenever its pin changes.
- Use [Android and Arch](docs/unixnu-dual.md) for stock-only dual boot. Keep the Linux default and both Arch slots. Preserve the backup, exact GPT checks and separate trial and commit operations. The [Arch-only path](docs/unixnu-linux.md) uses the same installer with global `--layout linux`. Preserve the minimum userdata reservation, v2 ABL DTB and standalone Stage 0. Never embed the Android kernel in this mode. All three layouts use SDAM2 header 0x44 and mailbox 0x50. Run `python3 tests/unixnu_host.py CLEAN_UPSTREAM` against the pinned checkout with Clang, LLD, LLVM, mtools and device-tree-compiler. Keep the private bundle and device state outside Git.
- The initial scope is source auditing and computer-based validation. Track the evidence in [the kernel comparison](docs/kernel-comparison.md), [the migration inventory](docs/package-migration.md) and [the hardware matrix](docs/hardware-matrix.md).
- Review [Erhai variants](docs/erhai-variants.md) before changing charging, firmware or memory assumptions. Run `bash scripts/audit-erhai-variants.sh` when refreshing OEM pins.
- The active desktop uses scripts/build-phonewave.sh, profiles/phonewave and packages/erhai-overrides. Use phonewave-image-erhai from my-arch-repo and ALARM Mesa, Freedreno and implicit layers. Keep Phonewave repo includes, service masks and official first-user setup. The SDDM profile is historical. Never publish private firmware, ROM data or calibration.
- Keep [s2idle](docs/desktop.md#erhai-suspend) opt-in until OPD2413 wake and lock-screen tests pass. Preserve upstream power-key handling and test manual, lid and rollback profiles.
- Keep the [charging policy](docs/desktop.md#charging-on-opd2413) opt-in. Test charge_types and charge_behaviour against the pinned Perpetua ABI. Verify the signed battery current on hardware.
- Use [Ubuntu fast charging with Denial PLC](docs/charging.md) for linux-erhai on C.34 QBG, and Denial charging for linux-erhai-lts. LTS is a project fallback on the shared Perpetua base. Review both pinned trees, the blob manifest and the control ABI together. Never combine the two SC8547 drivers. Keep the testing floor override restricted to supervised buck charging during a user hold.
- Keep graded cooling disabled by default. Run all three charging/test-*.c host tests and follow [thermal and power checks](docs/power.md) before evaluating any policy change.
- Keep both diagnostic commands out of default packages and images. When scripts/erhai-video.py, scripts/inspect-power.py or their tests change, refresh the commit and checksums in the optional [erhai-tools recipe](https://github.com/shaklow/my-arch-repo/tree/main/pkgs/erhai-tools/PKGBUILD) and bump its version. Preserve the Phonewave V4L2 baseline in [video checks](docs/video.md). Maintain the optional Iris driver only in [my-arch-repo](https://github.com/shaklow/my-arch-repo/tree/main/pkgs/erhai-iris-vaapi). Recheck the two display-delay controls before refreshing the Iris patch. Verify ffmpeg-denial in the manifest and distinguish compiled decoder support from hardware results.
- Require explicit user authorization for physical partition changes, firmware flashing, data erasure and device reboot. Treat the OPD2413 firmware and boot path as unverified until the hardware matrix contains results from an actual device.

- New installs use a single expanded ext4 root. Keep the original 60 GiB image intact. Preserve split-layout update and recovery checks. For every UniXNU pin change, rebase patches/unixnu, prepare a fresh patched checkout and run `python3 tests/unixnu_storage.py CLEAN_UPSTREAM PATCHED_UPSTREAM` and `python3 -m unittest discover -s PATCHED_UPSTREAM/tests/installer -p test_install.py`. Keep the standalone and dual paths on a separate clean checkout.

## Build and test

- Start with `python3 -m json.tool sources.lock >/dev/null` and `bash -n` for edited shell scripts.
- The minimal workflow builds the signed base twice and publishes erhai-overrides. Keep the upstream pin and archive digest together in its recipe, advance pkgrel for content changes.
- Follow [desktop checks](docs/desktop.md). Test --profile phonewave and inspect the resolved package manifest. Verify both upstream hooks preserve repository order and Android slot management stays disabled by default. Keep slot-success.service masked even after explicit enrollment. Only erhai-slot-success may opt in, with active sshd.service, no Android OTA and matching UniXNU boot identity.
- See [Perpetua checks](docs/perpetua.md) for the pinned source, patches and check-only command. Historical Ubuntu and Omarchy audits are archived.
- Assemble the minimal rootfs on a native aarch64 Arch Linux ARM host using `sudo scripts/build-rootfs.sh /absolute/output-dir`. Use a signed package bundle for repeated package versions. Validate the resulting tarball with `scripts/verify-rootfs.py`.
- The previous Ubuntu artifacts cannot validate Perpetua. Run native ARM64 and UniXNU workflows when requested, then verify publication and both boot entries. Perpetua passed [native compilation and package checks](docs/perpetua.md). Hardware acceptance is pending.
- For historical boot comparisons only, verify the local Omarchy boot patch and compressed ESP with `python3 scripts/verify-boot-reference.py BOOTPATCH ESP`. It uses `mtools` and checks the locked inputs and ARM64 EFI binaries independently of the [UniXNU acceptance sequence](docs/hardware-matrix.md#first-boot-and-recovery-sequence).
- Keep the daily Mesa check aligned on main and arch-erhai-unixnu. Only the full set goes to the ARM64 main repository. See docs/mesa-audit.md. The [ARM64 Mesa run](https://github.com/shaklow/arch-erhai/actions/runs/46402172365) built and installed the four `1:26.3.1-3.1` test packages together. It verified surfaceless EGL, Freedreno ICD loading and llvmpipe enumeration. Extract the artifact's tar and verify `SHA256SUMS` before using the package set.
- The [ARM64 A8xx candidate run](https://github.com/shaklow/arch-erhai/actions/runs/46408989021) passed 37 focused NIR tests and built and installed the four `1:26.3.1-3.2` packages. Build its recipe with `scripts/stage-mesa.sh --a8xx-runtime-unroll BUILD_DIR`. Compare on-device compute output and performance against `1:26.3.1-3.1`.
- The ARM64 exact-width SSBO candidate `1:26.3.1-3.3` passed 42 focused NIR tests and the four-package pacman upgrade. Stage the recipe with `scripts/stage-mesa.sh --a8xx-typed-ssbo BUILD_DIR`. Extract the artifact's tar and check `SHA256SUMS` before using the packages. [ARM64 run](https://github.com/shaklow/arch-erhai/actions/runs/46416426562) · [Verified archive](https://github.com/shaklow/arch-erhai/actions/runs/46416426562/artifacts/15377958482)
- Record the exact command and outcome for each claimed verification. Distinguish source inspection, compilation, package assembly and physical-device results. Report the runner failure when a check is blocked.
- The old UKI/rEFInd feed is archived at `archive-uki-refind`. Publish successful native UniXNU builds through the default branch publisher. Advance the pacman package version when changing package contents. Keep local firmware, sensor ROM configuration and calibration out of published archives. [Legacy source](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind)

## Kernel series regression checks

- Build both series with `build-kernel.yml`. For manual replay use `package-kernel.yml` on the same branch with a successful series run. Check the exact kernel inputs before using its artifact. See [development evidence](docs/kernel-series.md#开发分支验证记录).
- Run `gcc -Wall -Wextra -Werror tests/series_menu.c -o /tmp/series-menu && /tmp/series-menu` and `bash tests/check-series-firmware.sh PATCHED_MACOS NEW_WORK_DIR`. Check the matching Mu and UniXNU pins, ABI directory, TOML grammar and fallback links together. Never publish private firmware.
- Keep the temporary x265 ABI compatibility recipe scoped to images with a missing ABI 217 dependency. Repeat the [Phonewave checks](docs/desktop.md#build) after any multimedia update.

## Root flashing

- Check Android snapshot status before destructive provisioning. Never auto-cancel a merge. Keep the macOS installer patch and the standalone trial checks aligned.
- Only use bitmap-based sparse encoding for a fresh Arch linux_rootfs. Keep full-span ordering, checkpoint validation and the separate trial/commit boundary. Run the storage and mocked fastboot tests with gcc, libext2fs development files and e2fsprogs. Keep all images, manifests and checkpoints private.

## Handoff

1. Follow [UniXNU provisioning](docs/unixnu.md). Match the Perpetua kernel with its modules and DTB. Use erhai-firmware and verify erhai-dsp.service before testing sensors. Preserve a working fallback on upgrades.
2. Verify Ext4Dxe reads the split files, ABL display handoff, the live device tree, stock Bluetooth firmware and PMIC SDAM2 access. Phonewave lacks display-manager.service. Clear attempts manually after verified Arch login. Only test erhai-boot-healthy.service with a compatible display manager.
3. Verify first-user login, Denial Mesa, battery, auto-pairing, +x rotation, pen, local firmware, and boot acceptance for all four layouts. Record hardware results separately.

## Analog audio handoff

Pair the OPD2413 kernel with erhai-overrides and alsa-ucm-phonewave. Keep the Pad3 topology and UCM alias aligned with the DT card name. Test impedance, speaker protection, USBSS and charging on hardware.

## Phonewave validation

- Run `python3 -m unittest discover -s tests`. The [unified-root run](https://github.com/shaklow/arch-erhai/actions/runs/49190225622) also exercises the patched upstream installer and offline ext4 growth.
- See [desktop validation](docs/desktop.md#verified-arm64-artifacts) for the exact native commands and artifact. First attempt failed on /dev/fd after pacstrap. Re-mounting proc and dev for setup fixed it. Preserve the target's service masks before archiving.
- If publication receives HTTP 403 on a historical workflow revision, verify the artifact SHA and the exact source run, use a lightweight input tag on that commit, and dispatch publish-unixnu.yml with that run ID. The workflow checks the existing tag before release. [Successful publication](https://github.com/shaklow/arch-erhai/actions/runs/49077049993).

## Tablet releases

- Keep the host bundle separate. The tablet release overlay in `tablet/pack.py` adds automatic deployment only to fresh OPD2413 Linux + macOS layouts. Never use a receipt containing `arch_sha256` for a manual flash. Verify the pinned upstream checksums, initial download failure, install, resume and macOS reinstall with `python3 tablet/check.py PATCHED`.
- Build the root and UI in tablet.yml and tablet-ui.yml. Record a new immutable tag and the two successful run IDs in `tablet/revision`. Create the matching tag and an empty draft prerelease with tablet/release.md before staging. The stage workflow verifies the inputs and uploads to that draft. Inspect its assets before publishing. Retain all published assets at their original URLs for recovery. No Apple inputs, credentials, signing keys or device backups belong in these releases.
