# OPD2413 hardware acceptance

> For the current [Phonewave profile](desktop.md), use the first-user wizard, Denial Mesa, official steinerd and erhai-overrides. SDDM, private sensor packages, GNOME, stock Arch Mesa and Ubuntu UCM refer to earlier profiles. Upstream currently disables system sleep.

Review [Erhai variants](erhai-variants.md) and identify the stock gauge and charging profile before testing fast charging.

Physical-device testing is deferred. Ubuntu already reports results for its own ABL-based system. Each row below needs independent evidence for Arch with the selected boot path and matching device packages.

| Check | Initial evidence and acceptance |
| --- | --- |
| Unified ext4 root | Pending on both capacities. Compare GPT and filesystem sizes, check /home shares /, boot both kernel slots, verify a patched macOS update preserves GPT, Arch files, menu and user data. Test stock recovery separately. |
| Arch only | Test [standalone Stage 0](unixnu-linux.md) on both storage sizes. Verify direct cold and warm boots, Linux-only inventory, volume-key fallback, Fastboot, trial guard, backup and stock restoration. Hardware results pending. |
| Android + Arch | Verify [the dual path](unixnu-dual.md) separately on 256 and 512 GB hardware. Check backups, memory match, temporary Arch login, SDAM2 clear, persistent boot readback, Android recovery and cold and warm boots. Never mark the trial successful from the host alone. |
| Iris decode | Run the [video checks](video.md) with 8-bit and 10-bit samples. Record frame matches, mpv decoder, GStreamer buffers and Firefox logs separately. |
| Thermal and power | Record [power snapshots](power.md), zone bindings, scheduler and charge current. Evaluate plc2 separately with supervised tests. |
| Device identity | Record OPD2413 model, RAM variant, ColorOS build, panel and touch family and UFS layout. Identify stock recovery and backups before requesting authority for device changes. |
| Stage 0 and UniXNU v0.9.1 | Verify the three cold-boot paths, Ext4Dxe reads, live DTB and ABL display handoff. Check touch, keyboard and language selection in the graphical picker, the installed-system bitmap, manual Arch fallback and Linux/macOS warm switching through PMIC SDAM2. |
| Perpetua migration | Use `7.3.7-perpetua-erhai-1` with its matching DTB and modules. Require TTY login, root on the chosen UFS PARTUUID, network, three cold boots and three warm boots. |
| Storage and networking | Use an ordinary dedicated file on the Linux filesystem for fio and check UFS errors after load and resume. Verify Wi-Fi join, stable addressing and reconnection, Bluetooth and SSH. |
| Display and input | Start at 120 Hz. Verify internal/USB-C displays, touch mapping in each orientation, pen pressure, keyboard F-keys and hotplug, and cover input gating. |
| Charging candidate | Follow [Ubuntu and PLC checks](charging.md). Verify QBG identity, idle and loaded pack current, thermal hold, USB mux release and recovery on each adapter. Pending. |
| Charging policy | [Commands](desktop.md#charging-on-opd2413). Compare idle and loaded net battery current, temperature and SOC for Standard, pause, PLC and auto. Verify unplug, replug, cold boot, threshold, low-battery override and both resets. |
| Suspend and charge | Record `s2idle` state and wake sources, 30 manual and 30 lid cycles, 100 DPMS cycles, timed idle suspend, unattended battery drain and resume after CPU/GPU/storage load. Include USB data, fast charge and external-display cases. |
| Audio and sensors | Verify speaker, microphone, Bluetooth and USB/DP audio, and record stock speaker protection limitations. Verify all orientations, ambient light, and stopping and restarting sensor streams over sleep. |
| USB-C analog headset | [Setup](package-migration.md#usb-c-analog-audio). Check both orientations, boot with headset attached, TRS and CTIA TRRS, stereo separation, headset recording, speaker mute and internal mic recovery, buttons and impedance readings. Repeat insertion and removal during sleep, then test USB, charge, DP and digital audio. Record jack events and PM logs. |
| Adreno compute | Compare Mesa `3.1`, `3.2` and `3.3` on the same kernel. Check aligned and unaligned storage-buffer addresses, descriptor arrays and dynamic offsets, exact `vec3` results and robustness2. Record GPU errors and compare output before measuring performance. |
| Denial sensors | Confirm the axis with `steinerctl raw accel 25` and check that Denial rotates the internal panel. Tap each corner and draw with the pen in all four orientations. Check rotation lock, screen off/on and sleep/resume. Enable Denial's automatic brightness and verify the panel responds to ambient light. Record whether `steinerd` releases and reclaims sensor streams while the FastRPC file server stays up. [Setup and rollback](package-migration.md#denial-sensor-backend) |
| Desktop | Use the [Denial desktop image](desktop.md) with stock Mesa first. Verify SDDM touch and on-screen password entry, Denial Wayland login, logout back to the greeter, lock and unlock, suspend and resume, and usable scale and touch mapping. Record the DRM connector and mode before setting display defaults. Check Fcitx5 input in Wayland and Xwayland applications. |
| Update and recovery | Verify the four boot files and matching modules. Check that the v0.9.1 incremental update preserves the existing Arch menu and user data on a compatible v0.6.x installation. Check ColorOS OTA recovery and Arch kernel fallback when a later kernel is available. |

## Read-only collection

Save `installer/erhai-plan probe` as JSON when ADB is available. Run `installer/erhai-plan doctor` on that file. The `plan` subcommand takes the root and ESP PARTUUIDs of existing test partitions and reports the proposed selection. Supply the recorded `sfdisk --json` output with `--layout` to confirm each selected PARTUUID, GPT type and byte geometry. Repeat `--layout` when the root and ESP are on different UFS LUNs. UEFI visibility and the filesystems still require device checks.

From Android, collect `adb shell getprop ro.product.model`, `adb shell getprop ro.build.display.id`, `adb shell cat /proc/meminfo` and, where readable, `adb shell ls -l /dev/block/by-name`. Collect device logs locally and remove device identifiers before sharing.

From each Linux boot, record `uname -r`, `cat /proc/cmdline`, `findmnt -no SOURCE,FSTYPE /`, `lsblk -o NAME,SIZE,FSTYPE,PARTLABEL,PARTUUID`, DTB model and compatible strings under `/sys/firmware/devicetree/base`, and the kernel journal. Compare mount source, filesystem, EFI state and any UFS, DTB or remoteproc errors before testing userspace features.

## First boot and recovery sequence

1. Record the exact device and Android build, current Android slot, readable partition map, and the stock boot files for the slot under test. Verify the archive below. Keep the matching stock images and a copy of the partition map available from a separate machine.
2. At the authorized device session, follow [UniXNU provisioning](unixnu.md), confirm the new root PARTUUID and bootloader recovery access, then verify the Android and macOS entries before Arch.
3. Boot the shared v1.0.2 kernel and record UEFI logs, DTB and ABL display handoff, and display state. Verify stock Bluetooth firmware selection, USB-C operation in both orientations, and pen charging.
4. Record `sudo boot-switch dump` and `sudo boot-switch boot-stage` from Arch. Exercise `boot-switch` from Arch and macOS, then verify the graphical boot health service clears the counters. With a future kernel revision, verify both menu entries after a live pacman update and exercise [`erhai-boot rollback`](unixnu.md#更新内核与回退).

## Offline backup files

The installer can archive existing local copies of `boot_a.img`, `init_boot_a.img` and `vendor_boot_a.img`, or their slot B equivalents, with the saved JSON partition table. Supply observations for the same device and Android build.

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
