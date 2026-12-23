# OPD2413 hardware acceptance

> For the current [Phonewave profile](desktop.md), use the first-user wizard, Denial Mesa, official steinerd and erhai-overrides. SDDM, private sensor packages, GNOME, stock Arch Mesa and Ubuntu UCM refer to earlier profiles. Upstream currently disables system sleep.

Review [Erhai variants](erhai-variants.md) and identify the stock gauge and charging profile before testing fast charging.

Physical-device testing is deferred. Ubuntu already reports results for its own ABL-based system. Each row below needs independent evidence for Arch with the selected boot path and matching device packages.

| Check | Initial evidence and acceptance |
| --- | --- |
| Unified ext4 root | Pending on both capacities. Compare GPT and filesystem sizes, check /home shares /, boot both kernel slots, verify a patched macOS update preserves GPT, Arch files, menu and user data. Test stock recovery separately. |
| Arch + macOS | Check [linux-macos](unixnu.md) on both storage sizes. Verify the default macOS entry, Arch Advanced, the absence of Android in Stage 0 and boot-switch, and a same-layout update preserving the Arch root and menu. |
| Arch only | Test [standalone Stage 0](unixnu-linux.md) on both storage sizes. Verify direct cold and warm boots, Linux-only inventory, volume-key fallback, Fastboot, trial guard, backup and stock restoration. Hardware results pending. |
| Android + Arch | Verify [the dual path](unixnu-dual.md) separately on 256 and 512 GB hardware. Check backups, memory match, temporary Arch login, SDAM2 clear, persistent boot readback, Android recovery and cold and warm boots. Never mark the trial successful from the host alone. |
| Iris decode and encode | Run the [video checks](video.md) with 8-bit and 10-bit samples. Record frame matches, mpv decoder, GStreamer V4L2 and VA buffers, Firefox logs, H.264 and HEVC encode round trips and Iris IRQ deltas separately. |
| Thermal and power | Record [power snapshots](power.md), zone bindings, scheduler and charge current. Evaluate [plc5 recovery](charging.md#low-battery-recovery-in-plc5) separately on OPPO SuperVOOC and UFCS. Check 15%/20% thresholds, protocol release, thermal priority, suspend veto and recovery after unplug. |
| Device identity | Record OPD2413 model, RAM variant, ColorOS build, panel and touch family and UFS layout. Identify stock recovery and backups before requesting authority for device changes. |
| Stage 0 and UniXNU v0.14.0 | Verify the three cold-boot paths, Ext4Dxe reads, live DTB and ABL display handoff. Check touch, keyboard and language selection in the graphical picker, the installed-system bitmap, manual Arch fallback and Linux/macOS warm switching through PMIC SDAM2. |
| Perpetua migration | Use `7.3.10-perpetua-erhai-1` with its matching DTB and modules. Require TTY login, root on the chosen UFS PARTUUID, network, three cold boots and three warm boots. |
| Storage and networking | Run fio on a dedicated test file on the Linux filesystem. Check UFS errors, Wi-Fi, Bluetooth and networking after load and resume. Verify sshd.service starts and key login works after reboot and resume. |
| Display and input | Start at 120 Hz. Verify internal/USB-C displays, touch mapping in each orientation, pen pressure, keyboard F-keys and hotplug, and cover input gating. |
| Default fast charging | Follow [Ubuntu and PLC checks](charging.md). Verify QBG identity, idle and loaded pack current, thermal hold, USB mux release and recovery on each adapter. Pending. |
| Charging policy | [Commands](desktop.md#charging-on-opd2413). Compare idle and loaded net battery current, temperature and SOC for Standard, pause, PLC and auto. Verify unplug, replug, cold boot, threshold, low-battery override and both resets. |
| Suspend and charge | Record `s2idle` state and wake sources, 30 manual and 30 lid cycles, 100 DPMS cycles, timed idle suspend, unattended battery drain and resume after CPU/GPU/storage load. Include USB data, fast charge and external-display cases. |
| Audio and sensors | Verify speaker, microphone, Bluetooth and USB/DP audio, and record stock speaker protection limitations. Verify all orientations, ambient light, and stopping and restarting sensor streams over sleep. |
| USB-C analog headset | [Setup](package-migration.md#usb-c-analog-audio). Check both orientations, boot with headset attached, TRS and CTIA TRRS, stereo separation, headset recording, speaker mute and internal mic recovery, buttons and impedance readings. Repeat insertion and removal during sleep, then test USB, charge, DP and digital audio. Record jack events and PM logs. |
| Adreno compute | Establish a baseline on Arch Linux ARM Mesa. Compare the [archived Mesa experiments](mesa-audit.md) only in a separate test environment. Check alignment, dynamic offsets, vec3 and robustness2 before comparing performance. |
| Denial sensors | Follow [Phonewave integration](desktop.md#board-integration-and-acceptance). Check hexagonrpcd and steinerd, rotation lock, auto-brightness, touch and pen at each corner across four orientations. Repeat after screen off and resume. |
| Desktop | Verify [Phonewave](desktop.md) first-user setup and denial.service, Wayland login, touch input, locking, unlock and resume. Record scaling, DRM connector and mode. |
| Update and recovery | Verify the four boot files and matching modules. On triple boot test [patched macOS updates](unixnu.md#增量升级-macos-和-unixnu) on both supported partition layouts. Check fallback after installing a second kernel. Avoid ColorOS OTA and relocking with modified boot partitions. |

## Read-only collection

The optional legacy planner examines existing partitions. Use the chosen UniXNU installer to generate the new partition plan and PARTUUID.

Save `installer/erhai-plan probe` as JSON when ADB is available. Run `installer/erhai-plan doctor` on that file. The `plan` subcommand takes the root and ESP PARTUUIDs of existing test partitions and reports the proposed selection. Supply the recorded `sfdisk --json` output with `--layout` to confirm each selected PARTUUID, GPT type and byte geometry. Repeat `--layout` when the root and ESP are on different UFS LUNs. UEFI visibility and the filesystems still require device checks.

From Android, collect `adb shell getprop ro.product.model`, `adb shell getprop ro.build.display.id`, `adb shell cat /proc/meminfo` and, where readable, `adb shell ls -l /dev/block/by-name`. Collect device logs locally and remove device identifiers before sharing.

From each Linux boot, record `uname -r`, `cat /proc/cmdline`, `findmnt -no SOURCE,FSTYPE /`, `lsblk -o NAME,SIZE,FSTYPE,PARTLABEL,PARTUUID`, DTB model and compatible strings under `/sys/firmware/devicetree/base`, and the kernel journal. Compare mount source, filesystem, EFI state and any UFS, DTB or remoteproc errors before testing userspace features.

## First boot and recovery sequence

1. Record the device, ColorOS build, active slot and original GPT. Back up personal data separately. Retain the installer’s own work directory, private bundle and original boot images off-device.
2. Follow the selected [Arch only](unixnu-linux.md), [Android + Arch](unixnu-dual.md) or [triple-boot](unixnu.md) procedure. Verify fastboot recovery access and the new root PARTUUID. Test only the OS entries in that layout.
3. Boot the matching Perpetua kernel and record UEFI logs, DTB and ABL display handoff. Verify erhai-firmware and erhai-dsp.service, Bluetooth, both USB-C orientations and pen charging.
4. Record `sudo boot-switch list`, `sudo boot-switch dump` and `sudo boot-switch boot-stage`. After a successful Arch login and root verification, run `sudo boot-switch clear-attempts` and confirm zero launcher, boot_bin, macos and linux guard counters with `sudo boot-switch dump`. Phonewave lacks the display-manager.service required by erhai-boot-healthy.service. Follow the trial and commit gates in the chosen guide. After an upgrade test both kernel slots and [rollback](unixnu.md#更新内核与回退).

## Offline backup files

The optional `erhai-plan` archive below is for offline inspection only. UniXNU restore requires its own backup directory and installation records. Current single and dual installers require active slot A. Use observations and original images from the same tablet and build.

```sh
installer/erhai-plan backup observations.json --slot a --images ./stock-images \
    --layout partition-layout.json --output opd2413-slot-a.tar
installer/erhai-plan verify-backup opd2413-slot-a.tar
```

The archive retains the slot and SHA-256 of each file. Check the archive before using it for a later recovery plan.

## Cover, suspend and charging baseline

The Perpetua DTB declares the Hall switch as `EV_SW` / `SW_LID` with wake enabled. Check the [Erhai test profiles](desktop.md#erhai-suspend) in order. First verify the upstream lock-only default, then manual suspend, then battery lid suspend and cover-open wake. Check the lock screen after resume. On AC verify lock and continued charging. With an external display verify that lid close keeps the session running. Repeat after disabling the policy to confirm rollback. Test both the regular and candidate charging drivers separately.

Record this state at idle and after resume. Repeat while unplugged, on USB power and attached to an external display. Save the kernel journal alongside the output to link PMIC GLINK, Type-C and power-supply changes to each test.

```sh
erhai-sleep status
systemd-analyze cat-config systemd/sleep.conf
systemd-analyze cat-config systemd/logind.conf
systemd-inhibit --list
cat /sys/power/mem_sleep
for supply in /sys/class/power_supply/*; do
  [ -r "$supply/uevent" ] || continue
  printf '\n%s\n' "$supply"
  cat "$supply/uevent"
done
```
