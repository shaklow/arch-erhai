# Denial Mobile kernel for UniXNU

The active pin is `perpetua_kernel` in [sources.lock](../sources.lock). The migration starts at [linux-perpetua 0c4e7e76](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8) on Linux 7.3.7. Upstream describes the international OPD2415. This port targets OPD2413 on C.34 and keeps the Arch user space. The [previous integration](https://github.com/shaklow/arch-erhai/tree/7966a057c63160e695fb1be3c972fdcf049133f5) and `ubuntu_kernel` pin are retained for comparison and recovery.

## Local differences

- Read the upstream fragment order with `devices/config --fragments erhai`. Apply [unixnu.config](../kernel/unixnu.config) last. UniXNU passes the external DTB, command line and initrd. Disable Android FDT substitution to preserve the installed OS inventory. Keep the UFS PHY built in for early root access, and retain BTF including modules.
- [OPD2413 board changes](../kernel/opd2413.patch) adapt the [Ubuntu C.34 reservation](https://github.com/yzddmr6/linux-sm8750/commit/44bb81e03b7c), ramoops and PMK8550 RTC offset. Confirm the live firmware map before assuming the 18 MiB reservation and ramoops address are safe on other firmware. The SDAM2 RTC cell at 0xbc is separate from the boot mailbox at 0x44. The board requests the locally packaged Ubuntu firmware paths and the existing OnePlus-Pad-2-Pro AudioReach topology. Keep the upstream panel and splash. Package the compiled sm8750-oneplus-erhai.dtb under the existing sm8750-erhai.dtb filename.
- [Touchpad](../kernel/pogo.patch) adapts [the palm and heartbeat fix](https://github.com/yzddmr6/linux-sm8750/commit/e87020348141086978e542fcd9661fbf4359e82a) to Denial's UART driver. A heartbeat may clear contacts only after a frame error and 250 ms without valid touch reports. Keep keyboard state intact.
- [WCD939x](../kernel/erhai-headset.patch) keeps the Arch impedance, early plug and error cleanup changes with [Ubuntu's runtime PM fix](https://github.com/yzddmr6/linux-sm8750/commit/b2de39d2af48). Use Denial's own USBSS suspend handling, MBHC and connector graph. Verify UCM routing, speaker channels, headphone gain, microphone, charging with an adapter, plug at boot and suspend/resume on hardware. Keep the local firmware and ROM configuration private.

## Checks and updates

Use a clean checkout of the pinned source. Install the build workflow's tools including pahole and device-tree-compiler. On x86_64 export ARCH=arm64 and CROSS_COMPILE=aarch64-linux-gnu- with a matching cross compiler. Use an external output directory.

```sh
python3 scripts/sync-ubuntu-upstream.py
python3 tests/audio/verify-impedance.py ../original
bash scripts/build-kernel.sh --check-only ../original ../preflight
python3 -m unittest discover -s tests
```

At migration the preview found no changes. All 17 impedance cases, the configuration, kernelrelease and standalone DTB checks, and 21 project tests passed. The sparse source checkout contained the pinned Kconfig, scripts, device tree, headers and patched files. Standalone dtc emitted the same 19 warnings as the original board. No Image, modules, native headers or UniXNU packages were built for this migration. Verify those with the native workflow before installation. Prior Ubuntu build records apply only to the previous kernel.

The daily workflow on main checks the Perpetua branch and the Ubuntu firmware release independently. Same-version updates increment pkgrel and the module directory suffix. A new stable point release resets pkgrel after checking ancestry. Review a new series manually. Keep epoch=1 for the linux-erhai and headers selectors and their versioned dependencies so pacman can advance from 7.4.0rc2. Bump pkgrel and the release suffix together when changing local kernel contents.

Until publication, the signed selectors can still point to the previous kernel. For an existing system retain the working versioned package, modules and fallback entry. Check both entries with erhai-boot status before rebooting. Never substitute an old DTB or initramfs for the matching new files. Follow the [hardware matrix](hardware-matrix.md) including UFS, SDAM2, rotation, cover, stylus, USB-C, charging and three-system tests. Ubuntu-specific charging protocols and camera focus behavior need separate device checks.
