# Device package migration

> For the current [Phonewave profile](desktop.md), use the first-user wizard, Denial Mesa, official steinerd and erhai-overrides. SDDM, private sensor packages, GNOME, stock Arch Mesa and Ubuntu UCM refer to earlier profiles. Upstream currently disables system sleep.

## Current Phonewave packages

使用 [Phonewave](desktop.md) 和 [Arch 根文件系统制作流程](unixnu.md#准备-arch-根文件系统)。四种布局共用 `myarchrepo/erhai-firmware`。在已配置软件源的 aarch64 主机上用 `sudo pacman -Sw --cachedir "$PWD" erhai-firmware` 下载并核验签名，将 `FIRMWARE_PKG` 指向下载的包。仅将包文件放入 chroot。

### 已安装设备

先在外部保留原有本地固件包和可引导备份。确保本机仍有正确的 modem 槽及 super、persist 分区。原厂系统使用 B 槽且 EFI 未报告时，把 `_b` 写入 `/etc/erhai/android-slot`。升级会提示替换 `erhai-firmware-local`。安装后钩子会刷新已配置的 UniXNU 引导文件。

```bash
sudo pacman -Syu erhai-firmware
sudo erhai-boot verify
```

没有网络时可从另一台电脑获取[软件源包和签名](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)，将匹配的两个文件放入同一目录，在已信任仓库密钥的平板上执行 `sudo pacman-key --verify erhai-firmware-157-1-aarch64.pkg.tar.zst.sig erhai-firmware-157-1-aarch64.pkg.tar.zst`，成功后用 `sudo pacman -U ./erhai-firmware-157-1-aarch64.pkg.tar.zst` 安装。再次执行 `sudo erhai-boot verify`。不要强制覆盖其他包的文件。钩子或验证失败时保持开机，先修复再重启。

重启后检查 `systemctl status erhai-dsp.service hexagonrpcd@adsp.service steinerd.service`、`steinerctl list` 和 Wi-Fi 关联、获取地址及联网。仅能扫描不代表已连通。

### 固件来源

[软件源配方](https://github.com/shaklow/my-arch-repo/tree/main/pkgs/erhai-firmware) 从 Denial Erhai 的公开启动镜像提取 81 个文件，包含 WCN7860 的 board.bin。为现有内核补充触控和功放路径。保留 Phonewave 音频拓扑的机型映射。引导镜像本身无需刷写。设备启动时只读挂载对应的 modem 分区，加载 ADSP、CDSP 和 SOCCP 所需文件。未指定槽位时先检测 Android 槽，缺省 A，缺少 DSP 文件时尝试另一槽。单机配置和校准不进入软件源。

## Historical migration inventory

The priorities below describe porting work across earlier profiles. Installing the entire inventory would mix incompatible desktop, firmware and device services. Pass individual recipe names to build a subset. Enable device services only in a provisioned Erhai test system.

This inventory comes from Ubuntu `v0.7.0`'s [source packaging tree](https://github.com/yzddmr6/onepluspad-2pro-mainline/tree/v0.7.0/packaging) and Omarchy 4.5.0's packaged file list. Each port should keep a separate PKGBUILD and license notices. For scripts, check the interpreter, absolute paths, dependencies and unit ordering before running them. Arch systemd and udev vendor files belong under `/usr/lib`.

| Priority | Arch package | Source and migration |
| --- | --- | --- |
| P0 | `linux-erhai`, `linux-erhai-headers` | Build [Perpetua](perpetua.md) with the OPD2413 patches and external DTB. Keep the release-specific kernel and headers paired. |
| P0 | `erhai-firmware-local` | Verify and package 99 files from [Ubuntu Erhai v1.0.2](https://github.com/yzddmr6/onepluspad-2pro-mainline/tree/c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a). Build with `ERHAI_FIRMWARE_PACKAGING=/absolute/path/to/ubuntu-v1.0.2/packaging scripts/build-packages.sh dist/local-packages erhai-firmware-local`. Keep the stock ColorOS Bluetooth rampatch `qca/gngbtfw20.mbn` and NVM `qca/gngbtnv20.bin` paired. The other 97 firmware file hashes match the preceding manifest. The mkinitcpio hook embeds the verified local files. Keep firmware outside CI artifacts and import per-unit sensor calibration separately. |
| P0 | `erhai-device` | The recipe ports Bluetooth and Wi-Fi address generation, associated udev/service units, NetworkManager address policy and the tablet chassis assignment. Dependencies include bluez, Python, NetworkManager and systemd. Persist per-unit values locally. Exclude ABL switch and `flash-kernel` artifacts from the UEFI profile. |
| P0 | `erhai-cover`, `erhai-power` | The cover package follows the lid event and inhibits the named touchscreen and pen. Use logind for lid/suspend. The upstream power-key service and sleep markers depend on GNOME and its exclusive input grab. Assess power-key wake and charging with the minimal profile first. |
| P0 | `erhai-display` | Test Denial's DPMS. For a fallback, port the hardware-only backlight service and socket from `erhai-display-power` using Python and systemd. Its C adapter and GNOME unit drop-in target GNOME Settings Daemon 50 and are outside the Denial profile. |
| P0 | `erhai-mesa` | Start from Arch Linux ARM Mesa packaging. Use the [Mesa 26.3.1 source audit](mesa-audit.md) to choose patches and build compatible `mesa` and `vulkan-freedreno` packages from the same source generation. |
| P0 | `erhai-boot` | The pacman hooks publish a complete UniXNU boot set on the configured ext4 root and protect kernels referenced by the menu. Follow [UniXNU provisioning](unixnu.md) for staging and future kernel rollback. |
| P1 | `erhai-audio` | The recipe reuses the pinned Ubuntu AudioReach builder and route checks, and packages the topology, ALSA UCM, WirePlumber configuration and speaker utility. The vendor DSP speaker protection is currently absent. |
| P1 | `erhai-sensors`, `erhai-sensor-rom-local` | The private hexagonrpcd, libssc and iio-sensor-proxy builds use the Ubuntu source pins. The private proxy starts after an accelerometer sample check. The stock ROM configuration and per-unit registry are supplied locally. See the sensor setup below. |
| P1 | `erhai-steinerd` | Pinned Phonewave service for the Denial session. It reads the same SSC hub over QRTR and exposes `org.steinerd.Sensors1`. The local axis setting selects it over the private iio-sensor-proxy. |
| P1 | `erhai-tuned`, `erhai-zram` | Move Ubuntu's three TuneD profiles and tuned-ppd mapping out of `erhai-device-support`. The pinned balanced and performance profiles differ in boost and prime-core maximum frequency. Ship zram through zram-generator's vendor drop-in and keep the zstd kernel dependency. |
| P1 | Video decoding | Phonewave uses [ffmpeg-denial and V4L2](video.md). The standalone VA-API recipe remains optional. Verify playback on OPD2413. |
| P1 | Denial profile, `erhai-sddm` | The [desktop build](desktop.md) installs Denial's signed aarch64 packages and paired engine with the project SDDM settings. SDDM discovers the Denial Wayland session through `denial-session`. Check greeter keyboard, touch handling, session start, logout and unlock before adding a theme. |
| P2 | `erhai-camera`, `erhai-virtualization` | Build and verify ISP pipeline/tuning files and the Gunyah stack independently. |

Translate Debian dependencies to pacman names and versions. Use standard systemd and tmpfiles/sysusers mechanisms where possible. Trace `preinst`, `postinst`, `prerm` and `postrm` before reproducing lifecycle behavior. Keep state files and per-user Denial preferences outside package-owned paths.

## Legacy sensor setup

Only for the archived SDDM profile. Phonewave uses [upstream hexagonrpcd and steinerd](desktop.md#board-integration-and-acceptance).

Build the open-source stack along with the other device packages. To build the local ROM configuration package, supply the `packaging/sensors` directory of the locked Ubuntu `v0.7.0` checkout. The recipe verifies the size and SHA-256 of all 157 files before including them in the package.

```sh
scripts/build-packages.sh dist/packages erhai-sensors
ERHAI_SENSOR_ROM=/absolute/path/to/ubuntu-v0.7.0/packaging/sensors \
  scripts/build-packages.sh dist/local-packages erhai-sensor-rom-local
```

On the provisioned OPD2413, install the local ROM package and import that tablet's Android sensor registry with `erhai-sensors-import-registry`. Do this before the next boot with sensors enabled. The ADSP reads the configuration when its sensor domain attaches. Both backends use the same `erhai-sensors-rpcd.service`.

### Denial sensor backend

On an existing installation, get the updated `erhai-sensors` and `erhai-steinerd` from the signed ARM64 feed. The full desktop image already includes them and the local axis setting.

```sh
sudo install -Dm644 /usr/share/erhai/steinerd-top /etc/erhai/steinerd-top
sudo touch /etc/erhai/enable-sensors
```

Run the first command only when setting up the native backend, so a calibrated axis file survives updates. After the next boot on the device, check `journalctl -b -u erhai-sensors-rpcd -u steinerd` and run `steinerctl list`. Stand the panel upright with the unrotated image upright, then use `steinerctl raw accel 25` to find the axis closest to +9.8 m/s². `+x` is the starting candidate from Phonewave's Pad 3 configuration. If the result calls for a different axis, edit `/etc/erhai/steinerd-top` and restart `steinerd.service`. Use `steinerctl watch orientation` during the four-direction touch and pen check. Close the watch before the suspend test, since it holds its own claim. [Phonewave sensor and axis notes](https://github.com/denialwm/phonewave/blob/80488fed16ef80c2052df0d89a530c2c4bdcc8bb/devices/erhai/README.md#L159)

### Private iio-sensor-proxy backend

For the previous path, move `/etc/erhai/steinerd-top` out of the way and keep `/etc/erhai/enable-sensors`. Enable `erhai-sensors-sleep.service` for the private proxy's sleep coordination. On the next boot, udev selects the private proxy and its sample gate. Check `journalctl -b -u erhai-sensors-rpcd -u erhai-sensors-gate -u iio-sensor-proxy` and `/run/erhai-sensors/accel-gate.result`. To opt out of both Erhai backends, remove the `enable-sensors` marker before the next boot. No backend change requires reimporting the registry. Record results for the selected backend in the [hardware matrix](hardware-matrix.md).

## USB-C analog audio

On Phonewave use `alsa-ucm-phonewave`, the OnePlus-Pad3 topology and the card aliases in `erhai-overrides`. Use the [Perpetua kernel and matching DTB](perpetua.md). Start muted and verify the [headset checklist](hardware-matrix.md) at low volume. Keep the old `erhai-audio` package off this profile.

### Legacy Ubuntu audio port

For the previous Ubuntu-based profile only. Install `erhai-audio 0.7.0-2` alongside the [headset kernel and DTB](perpetua.md). The device package is separate from the desktop rootfs. The topology is firmware loaded when the sound card starts. Select the new boot entry with matching modules before testing. The UCM profile uses the stock routes when the DT endpoint or the new mixer is missing.

The [Phonewave audio graph](https://github.com/denialwm/phonewave/tree/1165f504b58ba2c082a862ae7be33c68d2255c5c/devices/erhai/audio) and [UCM controls](https://github.com/denialwm/phonewave/tree/1165f504b58ba2c082a862ae7be33c68d2255c5c/services/audio/ucm/ucm2/Qualcomm/sm8750/OnePlus-Pad3) are adapted to the Ubuntu sound card. MM1 stays on the speakers, MM2 remains reserved for DisplayPort, MM3 switches between the built-in microphones and the AMIC2 headset microphone on both channels. MM4 drives the analog headphone output at 48 kHz with the DSP gain capped at unity. The original speaker disable flag still applies. Digital USB headsets with a DAC use the USB audio driver independently.

Start muted and increase volume gradually. Check `aplay -l`, `arecord -l`, `alsaucm -c hw:CARD dump text` (replace CARD with the internal card index), `alsactl monitor` and `wpctl status`. Confirm jack transitions before testing playback. Check the kernel log for MBHC read failures, SoundWire errors or repeated timeouts. The OPD2415 thresholds and button assignments require OPD2413 verification.
