# Denial Mobile kernel for UniXNU

The active pin is `perpetua_kernel` in [sources.lock](../sources.lock). Release 3 uses [linux-perpetua f5ece4d2](https://github.com/denialwm/linux-perpetua/tree/f5ece4d2cb837a652958237e3c547c28bac0ee2f) on Linux 7.3.7. Upstream describes the international OPD2415. This port targets OPD2413 on C.34 and keeps the Arch user space. The [previous integration](https://github.com/shaklow/arch-erhai/tree/7966a057c63160e695fb1be3c972fdcf049133f5) and `ubuntu_kernel` pin are retained for comparison and recovery.

## Local differences

- Read the upstream fragment order with `devices/config --fragments erhai`. Apply [unixnu.config](../kernel/unixnu.config) last. UniXNU passes the external DTB, command line and initrd. Disable Android FDT substitution to preserve the installed OS inventory. Keep the UFS PHY built in for early root access, and retain BTF including modules.
- [OPD2413 board changes](../kernel/opd2413.patch) adapt the [Ubuntu C.34 reservation](https://github.com/yzddmr6/linux-sm8750/commit/44bb81e03b7c), ramoops and PMK8550 RTC offset. Confirm the live firmware map before assuming the 18 MiB reservation and ramoops address are safe on other firmware. The SDAM2 RTC cell at 0xbc is separate from the boot mailbox at 0x50–0x57 and its header at 0x44. The board requests the locally packaged Ubuntu firmware paths and the existing OnePlus-Pad-2-Pro AudioReach topology. Keep the upstream panel and splash. Package the compiled sm8750-oneplus-erhai.dtb under the existing sm8750-erhai.dtb filename.
- [Touchpad](../kernel/pogo.patch) adapts [the palm and heartbeat fix](https://github.com/yzddmr6/linux-sm8750/commit/e87020348141086978e542fcd9661fbf4359e82a) to Denial's UART driver. A heartbeat may clear contacts only after a frame error and 250 ms without valid touch reports. Keep keyboard state intact. Preserve [Perpetua clickpad support](https://github.com/denialwm/linux-perpetua/commit/396e4aa963dbb3d3daa1ba35f593419c39b89573). Both button bits generate BTN_LEFT and libinput maps secondary clicks. Test held drags, two-finger clicks, bottom-right clicks and palm rejection on OPD2413.
- [WCD939x](../kernel/erhai-headset.patch) keeps the Arch impedance, early plug and error cleanup changes with [Ubuntu's runtime PM fix](https://github.com/yzddmr6/linux-sm8750/commit/b2de39d2af48). Use Denial's own USBSS suspend handling, MBHC and connector graph. Verify UCM routing, speaker channels, headphone gain, microphone, charging with an adapter, plug at boot and suspend/resume on hardware. Keep the local firmware and ROM configuration private.

- [Iris decode order](../kernel/iris-decode-order.patch) adapts [Ubuntu's HFI gen2 controls](https://github.com/yzddmr6/linux-sm8750/commit/8165d466fb01b9c45d48513dc8571588be7ca154) for synchronous VA clients. Firmware ordering stays unchanged until requested. Recheck the [VA and V4L2 paths](video.md) together when updating Perpetua.

## Checks and updates

Use a clean checkout of the pinned source. Install the build workflow's tools including pahole and device-tree-compiler. On x86_64 export ARCH=arm64 and CROSS_COMPILE=aarch64-linux-gnu- with a matching cross compiler. Use an external output directory.

```sh
python3 scripts/sync-ubuntu-upstream.py
python3 tests/audio/verify-impedance.py ../original
bash scripts/build-kernel.sh --check-only ../original ../preflight
python3 -m unittest discover -s tests
```

On 2026-12-13 the upstream Erhai keyboard and WCD939x sources matched the pin byte for byte. Both local fixes remain necessary. All three patches applied cleanly. The 17 impedance cases, 43 project tests and board checks passed. Standalone dtc retained the 19 upstream warnings.

The [release 3 ARM64 build and packaging](https://github.com/shaklow/arch-erhai/actions/runs/49453958054) passed the external module and UniXNU boot file checks. The [signed feed](https://github.com/shaklow/my-arch-repo/actions/runs/49457121096) selects `1:7.3.7-3` and retains release 2. After verifying the database and four package signatures and SHA-256 values, extract the versioned kernel package. From its root, run

```sh
release=7.3.7-perpetua-erhai-3
store="$PWD/usr/lib/erhai/kernels/$release"
bash "$ARCH_ERHAI/kernel/check-dtb.sh" "$store/sm8750-erhai.dtb"
(cd "usr/lib/modules/$release" && sha256sum --quiet -c "$store/modules.sha256")
```

With `ARCH_ERHAI` pointing to the project checkout, the board checks and all 963 module hashes passed. The package uses Denial's SC8547 drivers. The [plc6 charging build](https://github.com/shaklow/arch-erhai/actions/runs/49453959105) is a separate test artifact. Hardware testing is pending.

The [release 2 ARM64 build and packaging](https://github.com/shaklow/arch-erhai/actions/runs/49224721322) compiled qcom-iris.ko with the new controls, checked the external module and ran the UniXNU boot file tests. The [release 2 feed](https://github.com/shaklow/my-arch-repo/actions/runs/49226922526) selected `1:7.3.7-2`. The optional VA package has a separate [native installation test](https://github.com/shaklow/arch-erhai/actions/runs/49225301827). No physical VPU was involved.

For release 1, the [native build job](https://github.com/shaklow/arch-erhai/actions/runs/49087368827/job/150995906402) built Image, DTB, modules and headers and checked an external module. The initial package upload failed because Actions rejects colons in filenames. The [successful packaging run](https://github.com/shaklow/arch-erhai/actions/runs/49089702893) reused the checksummed build, tested the initramfs and UniXNU boot files in a temporary root, and escaped the filename separator. The [signed feed](https://github.com/shaklow/my-arch-repo/actions/runs/49089889238) retains the actual version `1:7.3.7-1`. The downloaded index and four kernel packages passed signature checks. Package checksums, selector dependencies, the shipped DTB and 961 module hashes were verified.

The daily workflow on main checks the Perpetua branch and the Ubuntu firmware release independently. Same-version updates increment pkgrel and the module directory suffix. A new stable point release resets pkgrel after checking ancestry. Review a new series manually. Keep epoch=1 for the linux-erhai and headers selectors and their versioned dependencies so pacman can advance from 7.4.0rc2. Bump pkgrel and the release suffix together when changing local kernel contents.

For an existing system retain the working versioned package, modules and fallback entry. Check both entries with erhai-boot status before rebooting. Never substitute an old DTB or initramfs for the matching new files. Follow the [hardware matrix](hardware-matrix.md) including UFS, SDAM2, rotation, cover, stylus, USB-C, charging and three-system tests. Ubuntu-specific charging protocols and camera focus behavior need separate device checks.
