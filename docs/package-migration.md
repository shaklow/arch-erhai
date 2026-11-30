# Device package migration

The initial source-only PKGBUILDs provide `erhai-cover`, `erhai-zram`, `erhai-tuned` and `erhai-sddm`. Build them as an unprivileged user on Arch with `scripts/build-packages.sh dist/packages`. Enable device services only in a provisioned Erhai test system.

This inventory comes from Ubuntu `v0.7.0`'s [source packaging tree](https://github.com/yzddmr6/onepluspad-2pro-mainline/tree/v0.7.0/packaging) and Omarchy 4.5.0's packaged file list. Each port should keep a separate PKGBUILD and license notices. For scripts, check the interpreter, absolute paths, dependencies and unit ordering before running them. Arch systemd and udev vendor files belong under `/usr/lib`.

| Priority | Arch package | Source and migration |
| --- | --- | --- |
| P0 | `linux-erhai`, `linux-erhai-headers` | Use the pinned Ubuntu tree, its `sm8750-peripherals.config` and `erhai-firstboot.config`. Package Image, DTB and versioned modules. The headers package needs generated headers and the complete out-of-tree module build interface. Replace Ubuntu flash hooks with a specific UKI package transaction. |
| P0 | `erhai-firmware` | Inventory `firmware-manifest.json`, preserving paths used by the selected DTS and drivers. Split redistributable files from per-unit or restricted files. The latter need a local import and digest checks. |
| P0 | `erhai-device` | From `erhai-device-support`, port Bluetooth and Wi-Fi address generation, associated udev/service units and the NetworkManager drop-in. Dependencies include bluez, python, NetworkManager and systemd. Persist per-unit values locally. Exclude ABL switch and `flash-kernel` artifacts from the UEFI profile. |
| P0 | `erhai-cover`, `erhai-power` | Port the cover service and its input gate. Assign system lid/suspend to logind, with Denial free to manage locking and output. Review the upstream sleep hook, power-key service and inhibitors together. Keep charging services conditional on known sysfs interfaces and verify switching and external power on device. |
| P0 | `erhai-display` | Test Denial's DPMS. For a fallback, port the hardware-only backlight service and socket from `erhai-display-power` using Python and systemd. Its C adapter and GNOME unit drop-in target GNOME Settings Daemon 50 and are outside the Denial profile. |
| P0 | `erhai-mesa` | Start from Arch Linux ARM Mesa packaging. Inspect Ubuntu's `mesa/source.json`, check each patch against Arch Mesa, and build compatible `mesa` and `vulkan-freedreno` packages from the same source generation. |
| P0 | `erhai-boot` | Use the UKI approach from Omarchy's kernel package. Depend on mkinitcpio, kmod, systemd-ukify and an AA64 stub. Keep new and fallback UKIs and matching modules. Verify ESP identity and stage a complete artifact before updating the active path. |
| P1 | `erhai-audio` | Build the AudioReach topology from `audio/source.json`. Package ALSA UCM, the WirePlumber configuration and speaker control from `erhai-audio` with alsa-ucm-conf, alsa-utils and Python. The vendor DSP speaker protection is currently absent. |
| P1 | `erhai-sensors` | Build the pinned libssc, private hexagonrpcd and SSC-aware iio-sensor-proxy. Preserve the private state directory, sleep sequencing and udev rules. Per-unit registry import remains a separate local step. Verify orientation, ambient light and resume independently. |
| P1 | `erhai-tuned`, `erhai-zram` | Move Ubuntu's three TuneD profiles and tuned-ppd mapping out of `erhai-device-support`. The pinned balanced and performance profiles differ in boost and prime-core maximum frequency. Ship zram through zram-generator's vendor drop-in and keep the zstd kernel dependency. |
| P1 | `erhai-video` | Build the pinned Iris VA-API backend against Arch dependencies. Port `erhai-video-defaults` only for installed apps and verify support with multiple clients. |
| P1 | `erhai-desktop`, `erhai-sddm` | Use Denial's signed aarch64 packages and its paired engine. SDDM uses the installed Denial Wayland session via `denial-session`. Check greeter keyboard, touch handling, session start, logout and unlock before adding a theme. |
| P2 | `erhai-camera`, `erhai-virtualization` | Build and verify ISP pipeline/tuning files and the Gunyah stack independently. |

Translate Debian dependencies to pacman names and versions. Use standard systemd and tmpfiles/sysusers mechanisms where possible. Trace `preinst`, `postinst`, `prerm` and `postrm` before reproducing lifecycle behavior. Keep state files and per-user Denial preferences outside package-owned paths.
