# OPD2413 hardware acceptance

Physical-device testing is deferred. Ubuntu already reports results for its own ABL-based system. Each row below needs independent evidence for Arch with the selected boot path and matching device packages.

| Check | Initial evidence and acceptance |
| --- | --- |
| Device identity | Record OPD2413 model, RAM variant, ColorOS build, panel and touch family and UFS layout. Identify stock recovery and backups before requesting authority for device changes. |
| UEFI/rEFInd | Omarchy 4.5.0 documents boot on Pad 3 and lists the related Pad 2+ as untested. Restore access and verify Android after controlled testing on OPD2413. Compare actual UEFI memory map and DTB handoff. |
| Kernel A/B | Use the same test root filesystem. Try the Omarchy reference kernel with its DTB first, then the Ubuntu candidate with its own DTB. Require TTY login, root on the chosen UFS PARTUUID, network, three cold boots and three warm boots for each candidate. |
| Storage and networking | Use an ordinary dedicated file on the Linux filesystem for fio and check UFS errors after load and resume. Verify Wi-Fi join, stable addressing and reconnection, Bluetooth and SSH. |
| Display and input | Start at 120 Hz. Verify internal/USB-C displays, touch mapping in each orientation, pen pressure, keyboard F-keys and hotplug, and cover input gating. |
| Suspend and charge | Record `s2idle` state and wake sources, 30 manual and 30 lid cycles, 100 DPMS cycles, timed idle suspend, unattended battery drain and resume after CPU/GPU/storage load. Include USB data, fast charge and external-display cases. |
| Audio and sensors | Verify speaker, microphone, Bluetooth and USB/DP audio, and record stock speaker protection limitations. Verify all orientations, ambient light, and stopping and restarting sensor streams over sleep. |
| Desktop | Verify Denial session from SDDM with touch, on-screen keyboard, logout, lock, resumption and sane scale before accepting the desktop profile. |
| Update and recovery | Verify UKI plus matching modules for both current and fallback versions, pacman upgrade with an offline or full ESP, manual fallback, and ColorOS OTA recovery. Use file-backed fault simulations before trying devices. |

## Read-only collection

Save `installer/erhai-plan probe` as JSON when ADB is available. Run `installer/erhai-plan doctor` on that file. The `plan` subcommand takes the root and ESP PARTUUIDs of existing test partitions and reports the proposed selection. It leaves disk geometry and UEFI verification to the device acceptance steps.

From Android, collect `adb shell getprop ro.product.model`, `adb shell getprop ro.build.display.id`, `adb shell cat /proc/meminfo` and, where readable, `adb shell ls -l /dev/block/by-name`. Collect device logs locally and remove device identifiers before sharing.

From each Linux boot, record `uname -r`, `cat /proc/cmdline`, `findmnt -no SOURCE,FSTYPE /`, `lsblk -o NAME,SIZE,FSTYPE,PARTLABEL,PARTUUID`, DTB model and compatible strings under `/sys/firmware/devicetree/base`, and the kernel journal. Compare mount source, filesystem, EFI state and any UFS, DTB or remoteproc errors before testing userspace features.


## Offline backup files

The installer can archive existing local copies of `boot_a.img`, `init_boot_a.img` and `vendor_boot_a.img`, or their slot B equivalents, with the saved JSON partition table. Supply observations for the same device and Android build.

```sh
installer/erhai-plan backup observations.json --slot a --images ./stock-images \
    --layout partition-layout.json --output opd2413-slot-a.tar
installer/erhai-plan verify-backup opd2413-slot-a.tar
```

The archive retains the slot and SHA-256 of each file. Check the archive before using it for a later recovery plan.
