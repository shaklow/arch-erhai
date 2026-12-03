# Device package migration

Build the device PKGBUILDs as an unprivileged user on Arch with `scripts/build-packages.sh dist/packages`. Pass individual recipe names to build a subset. Enable device services only in a provisioned Erhai test system.

This inventory comes from Ubuntu `v0.7.0`'s [source packaging tree](https://github.com/yzddmr6/onepluspad-2pro-mainline/tree/v0.7.0/packaging) and Omarchy 4.5.0's packaged file list. Each port should keep a separate PKGBUILD and license notices. For scripts, check the interpreter, absolute paths, dependencies and unit ordering before running them. Arch systemd and udev vendor files belong under `/usr/lib`.

| Priority | Arch package | Source and migration |
| --- | --- | --- |
| P0 | `linux-erhai`, `linux-erhai-headers` | Use the pinned Ubuntu tree, its `sm8750-peripherals.config` and `erhai-firstboot.config`. Package Image, DTB and versioned modules. The kernel build exports the external-module tree using Kbuild and CI compiles a smoke module against it. `linux-erhai` and `linux-erhai-headers` select release-specific packages, so upgrading the meta package leaves the old modules in place. |
| P0 | `erhai-firmware` | The 7.4 candidate's local recipe verifies 99 firmware files from [Ubuntu Erhai v0.12.2](https://github.com/yzddmr6/onepluspad-2pro-mainline/tree/7b862f9066dbc53f8646e7513188c7adb4400280). Build it with `ERHAI_FIRMWARE_PACKAGING=/absolute/path/to/ubuntu-v0.12.2/packaging scripts/build-packages.sh dist/local-packages erhai-firmware-local`. The 78 files already used by the 7.2.15 baseline retain their hashes. The `erhai-firmware` mkinitcpio hook embeds the verified local files. Keep firmware outside CI artifacts and import per-unit sensor calibration separately. |
| P0 | `erhai-device` | The recipe ports Bluetooth and Wi-Fi address generation, associated udev/service units, NetworkManager address policy and the tablet chassis assignment. Dependencies include bluez, Python, NetworkManager and systemd. Persist per-unit values locally. Exclude ABL switch and `flash-kernel` artifacts from the UEFI profile. |
| P0 | `erhai-cover`, `erhai-power` | The cover package follows the lid event and inhibits the named touchscreen and pen. Use logind for lid/suspend. The upstream power-key service and sleep markers depend on GNOME and its exclusive input grab. Assess power-key wake and charging with the minimal profile first. |
| P0 | `erhai-display` | Test Denial's DPMS. For a fallback, port the hardware-only backlight service and socket from `erhai-display-power` using Python and systemd. Its C adapter and GNOME unit drop-in target GNOME Settings Daemon 50 and are outside the Denial profile. |
| P0 | `erhai-mesa` | Start from Arch Linux ARM Mesa packaging. Use the [Mesa 26.3.1 source audit](mesa-audit.md) to choose patches and build compatible `mesa` and `vulkan-freedreno` packages from the same source generation. |
| P0 | `erhai-boot` | The pacman hooks publish a versioned UKI on the configured root filesystem and protect visible UKIs and their matching modules. Rollback hides the failed UKI after checking the nominated fallback. Verify the filesystem identity and stage a complete artifact before updating the active path. The reference rootfs carries UKIs in `/boot` and the ESP carries rEFInd. |
| P1 | `erhai-audio` | The recipe reuses the pinned Ubuntu AudioReach builder and route checks, and packages the topology, ALSA UCM, WirePlumber configuration and speaker utility. The vendor DSP speaker protection is currently absent. |
| P1 | `erhai-sensors`, `erhai-sensor-rom-local` | The private hexagonrpcd, libssc and iio-sensor-proxy builds use the Ubuntu source pins. The private proxy starts after an accelerometer sample check. The stock ROM configuration and per-unit registry are supplied locally. See the sensor setup below. |
| P1 | `erhai-tuned`, `erhai-zram` | Move Ubuntu's three TuneD profiles and tuned-ppd mapping out of `erhai-device-support`. The pinned balanced and performance profiles differ in boost and prime-core maximum frequency. Ship zram through zram-generator's vendor drop-in and keep the zstd kernel dependency. |
| P1 | `erhai-video` | Use the standalone `erhai-iris-vaapi` recipe and its native session and HEVC parser tests. Application defaults and actual codec playback remain for later validation. |
| P1 | Denial profile, `erhai-sddm` | The [desktop build](desktop.md) installs Denial's signed aarch64 packages and paired engine with the project SDDM settings. SDDM discovers the Denial Wayland session through `denial-session`. Check greeter keyboard, touch handling, session start, logout and unlock before adding a theme. |
| P2 | `erhai-camera`, `erhai-virtualization` | Build and verify ISP pipeline/tuning files and the Gunyah stack independently. |

Translate Debian dependencies to pacman names and versions. Use standard systemd and tmpfiles/sysusers mechanisms where possible. Trace `preinst`, `postinst`, `prerm` and `postrm` before reproducing lifecycle behavior. Keep state files and per-user Denial preferences outside package-owned paths.

## Sensor setup

Build the open-source stack along with the other device packages. To build the local ROM configuration package, supply the `packaging/sensors` directory of the locked Ubuntu `v0.7.0` checkout. The recipe verifies the size and SHA-256 of all 157 files before including them in the package.

```sh
scripts/build-packages.sh dist/packages erhai-sensors
ERHAI_SENSOR_ROM=/absolute/path/to/ubuntu-v0.7.0/packaging/sensors \
  scripts/build-packages.sh dist/local-packages erhai-sensor-rom-local
```

On the provisioned OPD2413 test system, install both packages, import a copy of that tablet's Android sensor registry with `erhai-sensors-import-registry`, and create `/etc/erhai/enable-sensors`. Enable `erhai-sensors-sleep.service` for suspend testing. The private services start on the next authorized boot when the FastRPC node appears. The standard Arch proxy remains available before opt-in. The private services require the ROM configuration and the per-unit state under `/var/lib/erhai/sensors`.

Check `journalctl -b -u erhai-sensors-rpcd -u erhai-sensors-gate -u iio-sensor-proxy` and `/run/erhai-sensors/accel-gate.result` before recording orientation, light, compass and gyroscope results. Check that sensor streams close and reopen across suspend. Record those results in the [hardware matrix](hardware-matrix.md).
