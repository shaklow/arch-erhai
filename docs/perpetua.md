# Denial Mobile kernel for UniXNU

The active pin is `perpetua_kernel` in [sources.lock](../sources.lock). The default (-4) and LTS (-lts-4) series use [linux-perpetua 6aadb382](https://github.com/denialwm/linux-perpetua/tree/6aadb3824a35efd1964d60d941b2f5b6ea5fe9c0) on Linux 7.3.10. Upstream describes the international OPD2415. This port targets OPD2413 on C.34 and keeps the Arch user space. The [previous integration](https://github.com/shaklow/arch-erhai/tree/7966a057c63160e695fb1be3c972fdcf049133f5) and `ubuntu_kernel` pin are retained for comparison and recovery.

## December battery and transport update

The [122-commit comparison](https://github.com/denialwm/linux-perpetua/compare/3f760a095993...33bffc9cfad9) stayed on 7.3.7; [33bffc9c..6aadb382](https://github.com/denialwm/linux-perpetua/compare/33bffc9cfad9...6aadb3824a35) merges Linux 7.3.10, upstream MSM submitqueue priority ordering, Qualcomm Bluetooth wake handling during setup, and eight ath12k fixes including WCN7860 asynchronous SBS suppression. Key changes for Erhai include the following.

- [PMIC GLINK registration](https://github.com/denialwm/linux-perpetua/commit/a93b17e08b) prevents losing the RPMsg endpoint when the platform driver defers. The separate [UPower coldplug fix](charging.md#battery-discovery-at-boot) handles a working endpoint with late charger firmware.
- [PMIH0108 pin setup](https://github.com/denialwm/linux-perpetua/commit/33bffc9cfad9) combined `bias-high-impedance` with `bias-disable` and included `gpio15` and `gpio16`, which the OPD2413 C.34 SPMI arbiter denies to APPS (`sid=7`, `0x9640`/`0x9740`). From `7.3.10-2` onward, [opd2413.patch](../kernel/opd2413.patch) configures only APPS-writable `gpio12` (`pmk8550_vadc`) and `gpio18` (`board_temp`) with `bias-high-impedance;`, while `erhai-firmware 157-2` defers `thermal_generic_adc` until ADSP `charger_pd` disables `gpio16` and answers `qcom-battmgr-bat`. [ADC saturation](https://github.com/denialwm/linux-perpetua/commit/2c9e62c3e831) handles extreme Gen4 thermistor codes.
- Review [SM8750 gamma LUT](https://github.com/denialwm/linux-perpetua/commit/16dcd7a78a) and [DSI divider](https://github.com/denialwm/linux-perpetua/commit/4948ee6457) changes when comparing displays. Neither implements the local shared-CTL flush change.

## Local differences

- Read the upstream fragment order with `devices/config --fragments erhai`. Apply [unixnu.config](../kernel/unixnu.config) last. UniXNU passes the external DTB, command line and initrd. Disable Android FDT substitution to preserve the installed OS inventory. Keep the UFS PHY built in for early root access, retain BTF including modules, and re-enable `CONFIG_FRAMEBUFFER_CONSOLE=y` (disabled in upstream `mobile.config`) for early boot and shutdown console output.
- [OPD2413 board changes](../kernel/opd2413.patch) adapt the [Ubuntu C.34 reservation](https://github.com/yzddmr6/linux-sm8750/commit/44bb81e03b7c), ramoops, PMK8550 RTC offset, and APPS-writable PMIH0108 thermistor pinctrl states (`gpio12` and `gpio18`). Confirm the live firmware map before assuming the 18 MiB reservation and ramoops address are safe on other firmware. The SDAM2 RTC cell at 0xbc is separate from the boot mailbox at 0x50–0x57 and its header at 0x44. The board requests OPD2413 paths covered by the signed Denial firmware package and its compatibility aliases and the existing OnePlus-Pad-2-Pro AudioReach topology. Keep the upstream panel and splash. Package the compiled sm8750-oneplus-erhai.dtb under the existing sm8750-erhai.dtb filename.
- [Dual-DSI boot stream restart](../kernel/dsi-boot-stream.patch) rejects live ABL video-stream takeover on `oneplus,erhai` so `dsi_mgr_settle_boot_stream()` cleanly stops both DSI interfaces and runs `dsi_sw_reset()` + panel/DPU re-initialization on first modeset, while saving and reloading ABL's 70 ns `T_LPX` PHY lane timings before stopping the bootloader PLL in `dsi_7nm_phy_enable()`. Verified across consecutive cold reboots on `7.3.10-perpetua-erhai-testing-6` to eliminate right-half screen garbling during rapid 120 Hz transitions without white-screen regressions.
- [Touchpad](../kernel/pogo.patch) adapts [the palm and heartbeat fix](https://github.com/yzddmr6/linux-sm8750/commit/e87020348141086978e542fcd9661fbf4359e82a) to Denial's UART driver. A heartbeat may clear contacts only after a frame error and 250 ms without valid touch reports. Keep keyboard state intact. Preserve [Perpetua clickpad support](https://github.com/denialwm/linux-perpetua/commit/396e4aa963dbb3d3daa1ba35f593419c39b89573). Both button bits generate BTN_LEFT and libinput maps secondary clicks. Test held drags, two-finger clicks, bottom-right clicks and palm rejection on OPD2413.
- [WCD939x](../kernel/erhai-headset.patch) keeps the Arch impedance, early plug and error cleanup changes with [Ubuntu's runtime PM fix](https://github.com/yzddmr6/linux-sm8750/commit/b2de39d2af48). Use Denial's own USBSS suspend handling, MBHC and connector graph. Verify UCM routing, speaker channels, headphone gain, microphone, charging with an adapter, plug at boot and suspend/resume on hardware. Keep the local firmware and ROM configuration private.

- [Iris decode order](../kernel/iris-decode-order.patch) adapts [Ubuntu's HFI gen2 controls](https://github.com/yzddmr6/linux-sm8750/commit/8165d466fb01b9c45d48513dc8571588be7ca154) for synchronous VA clients. Firmware ordering stays unchanged until requested. Recheck the [VA and V4L2 paths](video.md) together when updating Perpetua.

- MSM queue priorities: Linux 7.3.10 ([Perpetua commit 683cc4d7](https://github.com/denialwm/linux-perpetua/commit/683cc4d76)) maps user priorities within a ring to HIGH, NORMAL and LOW while keeping KERNEL reserved for internal submissions, superseding the local `msm-priority.patch` used on 7.3.7. Both series continue to verify the mapping and entity array offsets before compilation via [check-msm-priority.py](../kernel/check-msm-priority.py). Check compositor frame times with a concurrent Turnip workload on hardware. GPU clocks, thermal policy and deadline boosts are unchanged.

## WCN7860 recovery and scans

Both series apply [ath12k-erhai.patch](../kernel/ath12k-erhai.patch) to the pinned Perpetua driver. Keep the Denial 157 firmware, DSP loader, NetworkManager defaults and radio power sequencing unchanged for comparison. The old audit compares Omarchy with Ubuntu. Its shared column does not describe Perpetua.

Perpetua `6aadb382` now carries upstream equivalents for three former local patches — [00aba6a9](https://github.com/denialwm/linux-perpetua/commit/00aba6a9b) (skip links without a radio on scan failure), [253ac0be](https://github.com/denialwm/linux-perpetua/commit/253ac0be2) (disable/enable CE interrupts once) and [08756f3a](https://github.com/denialwm/linux-perpetua/commit/08756f3a0) (keep WCN7860 out of asynchronous SBS) — alongside additional ath12k resume, thermal, TX-power and group-frame fixes. The remaining four changes in `ath12k-erhai.patch` come from [oneplus-erhai-linux](https://github.com/TheMojoMan/oneplus-erhai-linux), with the recovery gate also handling CRASH_FLUSH:

- [b84a9a24](https://github.com/TheMojoMan/oneplus-erhai-linux/commit/b84a9a245c80493dc072460d29e5eb90cbcce89b) prevent scan during firmware recovery (Jose Ignacio Tornos Martinez)
- [7a9988b9](https://github.com/TheMojoMan/oneplus-erhai-linux/commit/7a9988b92d7be463d40fd586d6aa15fd07435d42) track the firmware generation across recovery (Teguh Sobirin)
- [df00eefb](https://github.com/TheMojoMan/oneplus-erhai-linux/commit/df00eefbf5fe80e715410f9eda4e1c9af04ca2cd) replenish the RX buffers reaped without a complete MSDU (Joonhoe Kim)
- [0078c372](https://github.com/TheMojoMan/oneplus-erhai-linux/commit/0078c372b4f9a59b94a9a246846cb94ee9af9e81) send the computed scan priority to the firmware (Edouard Durand)

The observed 0x252 flags include REGISTERED, CRASH_FLUSH and RECOVERY. FW_READY_COMPLETE can be cleared by firmware stop. The log alone cannot identify the first failure. MHI RDDM and recovery FW_READY messages now record flags and generation. Do not bypass the reset guard or force a reset loop.

On OPD2413, keep a known bootable backup and save the previous boot journal. Test cold boots, repeated scans, association, DHCP and sustained traffic separately on 2.4 and 5 GHz. Check that a failed connection returns control without a kernel Oops. If recovery stays busy, capture the earliest MHI, QMI, PCIe and ath12k lines through the next FW_READY, including time stamps. Confirm Bluetooth and sensors still work. Hardware acceptance is pending.

## Checks and updates

Use a clean checkout of the pinned source. Install the build workflow's tools including pahole and device-tree-compiler. On x86_64 export ARCH=arm64 and CROSS_COMPILE=aarch64-linux-gnu- with a matching cross compiler. Use an external output directory.

```sh
python3 scripts/sync-ubuntu-upstream.py
python3 tests/audio/verify-impedance.py ../original
bash scripts/build-kernel.sh --check-only ../original ../preflight
python3 -m unittest discover -s tests
```

On 2026-12-13 the upstream Erhai keyboard and WCD939x sources matched the pin byte for byte. Both local fixes remain necessary. All three patches applied cleanly. The 17 impedance cases, 43 project tests and board checks passed. Standalone dtc retained the 19 upstream warnings.

The [release 3 ARM64 build and packaging](https://github.com/shaklow/arch-erhai/actions/runs/49453958054) passed the external module and UniXNU boot file checks. The [signed feed](https://github.com/shaklow/my-arch-repo/actions/runs/49457121096) selected `1:7.3.7-3` and retained release 2 at the time. After verifying the database and four package signatures and SHA-256 values, extract the versioned kernel package. From its root, run

```sh
release=7.3.7-perpetua-erhai-3
store="$PWD/usr/lib/erhai/kernels/$release"
bash "$ARCH_ERHAI/kernel/check-dtb.sh" "$store/sm8750-erhai.dtb"
(cd "usr/lib/modules/$release" && sha256sum --quiet -c "$store/modules.sha256")
```

With `ARCH_ERHAI` pointing to the project checkout, the board checks and all 963 module hashes passed. This historical package used Denial's SC8547 drivers, now provided by linux-erhai-lts. The [plc6 charging build](https://github.com/shaklow/arch-erhai/actions/runs/49453959105) is a separate test artifact. Hardware testing is pending.

The [release 2 ARM64 build and packaging](https://github.com/shaklow/arch-erhai/actions/runs/49224721322) compiled qcom-iris.ko with the new controls, checked the external module and ran the UniXNU boot file tests. The [release 2 feed](https://github.com/shaklow/my-arch-repo/actions/runs/49226922526) selected `1:7.3.7-2`. The optional VA package has a separate [native installation test](https://github.com/shaklow/arch-erhai/actions/runs/49225301827). No physical VPU was involved.

For release 1, the [native build job](https://github.com/shaklow/arch-erhai/actions/runs/49087368827/job/150995906402) built Image, DTB, modules and headers and checked an external module. The initial package upload failed because Actions rejects colons in filenames. The [successful packaging run](https://github.com/shaklow/arch-erhai/actions/runs/49089702893) reused the checksummed build, tested the initramfs and UniXNU boot files in a temporary root, and escaped the filename separator. The [signed feed](https://github.com/shaklow/my-arch-repo/actions/runs/49089889238) retains the actual version `1:7.3.7-1`. The downloaded index and four kernel packages passed signature checks. Package checksums, selector dependencies, the shipped DTB and 961 module hashes were verified.

The daily workflow on main checks the Perpetua branch. Same-version updates increment pkgrel and the module directory suffix. A new stable point release resets pkgrel after checking ancestry. Review a new series manually. Keep epoch=1 for the linux-erhai and headers packages so pacman can advance from 7.4.0rc2. Bump pkgrel and the release suffix together when changing local kernel contents.

Install another series for recovery. Run erhai-boot verify before rebooting. See [series management](kernel-series.md). Never substitute an old DTB or initramfs for the matching new files. Follow the [hardware matrix](hardware-matrix.md) including UFS, SDAM2, rotation, cover, stylus, USB-C, charging and three-system tests. Ubuntu-specific charging protocols and camera focus behavior need separate device checks.
