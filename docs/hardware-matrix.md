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
| Adreno compute | Compare Mesa `3.1`, `3.2` and `3.3` on the same kernel. Check aligned and unaligned storage-buffer addresses, descriptor arrays and dynamic offsets, exact `vec3` results and robustness2. Record GPU errors and compare output before measuring performance. |
| Desktop | Use the [Denial desktop image](desktop.md) with stock Mesa first. Verify SDDM touch and on-screen password entry, Denial Wayland login, logout back to the greeter, lock and unlock, suspend and resume, and usable scale and touch mapping. Record the DRM connector and mode before setting display defaults. Check Fcitx5 input in Wayland and Xwayland applications. |
| Update and recovery | Verify UKI plus matching modules for both current and fallback versions, pacman upgrade with an offline or full ESP, manual fallback, and ColorOS OTA recovery. Use file-backed fault simulations before trying devices. |

## Read-only collection

Save `installer/erhai-plan probe` as JSON when ADB is available. Run `installer/erhai-plan doctor` on that file. The `plan` subcommand takes the root and ESP PARTUUIDs of existing test partitions and reports the proposed selection. Supply the recorded `sfdisk --json` output with `--layout` to confirm each selected PARTUUID, GPT type and byte geometry. Repeat `--layout` when the root and ESP are on different UFS LUNs. UEFI visibility and the filesystems still require device checks.

From Android, collect `adb shell getprop ro.product.model`, `adb shell getprop ro.build.display.id`, `adb shell cat /proc/meminfo` and, where readable, `adb shell ls -l /dev/block/by-name`. Collect device logs locally and remove device identifiers before sharing.

From each Linux boot, record `uname -r`, `cat /proc/cmdline`, `findmnt -no SOURCE,FSTYPE /`, `lsblk -o NAME,SIZE,FSTYPE,PARTLABEL,PARTUUID`, DTB model and compatible strings under `/sys/firmware/devicetree/base`, and the kernel journal. Compare mount source, filesystem, EFI state and any UFS, DTB or remoteproc errors before testing userspace features.

## First boot and recovery sequence

Before the device session, use `mtools`, `zstd` and the offline checker to verify the Omarchy boot patch and the compressed ESP extracted from its 4.5.0 installer. The output confirms the firmware embedded in the Android-format boot image and records the hashes of the reference rEFInd, Android launcher and filesystem drivers.

```sh
python3 scripts/verify-boot-reference.py erhai-bootpatch.zip omarchy-esp.img.zst
```

1. Record the exact device and Android build, current Android slot, readable partition map, and the stock boot files for the slot under test. Verify the archive below. Keep the matching stock images and a copy of the partition map available from a separate machine.
2. At the authorized device session, confirm the UFS partitions and recovery access before touching the Android boot path. Compare the actual ESP and root PARTUUIDs against the saved plan. Record whether the device exposes both volumes in the rEFInd log.
3. Confirm the rEFInd Android entry returns to the original ColorOS installation. Then boot the Omarchy reference and the Ubuntu candidate against the same provisioned test root, using the DTB paired with each kernel. Save the two sets of logs before enabling optional device packages.
4. Verify the visible fallback UKI and its matching modules before trying a package update. Use the rEFInd menu to select the fallback if the candidate fails. Once a fallback boots, use [`erhai-boot rollback`](uki.md#kernel-packages-and-rollback) to hide the failed entry and confirm Android still boots. Handle recovery of the Android boot images against the verified archive and the recorded slot in a separately authorized session.

## Offline backup files

The installer can archive existing local copies of `boot_a.img`, `init_boot_a.img` and `vendor_boot_a.img`, or their slot B equivalents, with the saved JSON partition table. Supply observations for the same device and Android build.

```sh
installer/erhai-plan backup observations.json --slot a --images ./stock-images \
    --layout partition-layout.json --output opd2413-slot-a.tar
installer/erhai-plan verify-backup opd2413-slot-a.tar
```

The archive retains the slot and SHA-256 of each file. Check the archive before using it for a later recovery plan.

## Cover, suspend and charging baseline

The Ubuntu candidate's DTB declares the cover Hall switch as `EV_SW`/`SW_LID`, with wake on cover-open. The Arch `erhai-cover` service handles touch and pen gating. The same switch event remains available to logind for suspend. The upstream power-key helper uses GNOME lock and backlight APIs and consumes a suspend marker before acting on a wake press. Check the logind policy and power-key wake behavior before adding a graphical power-key action.

Record this state at idle and after resume. Repeat while unplugged, on USB power and attached to an external display. Save the kernel journal alongside the output to link PMIC GLINK, Type-C and power-supply changes to each test.

```sh
systemd-analyze cat-config systemd/logind.conf
systemd-inhibit --list
cat /sys/power/mem_sleep
for supply in /sys/class/power_supply/*; do
  [ -r "$supply/uevent" ] || continue
  printf '\n%s\n' "$supply"
  cat "$supply/uevent"
done
```
