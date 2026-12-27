# UniXNU 安装 Arch + macOS 或 Android + Arch + macOS

源码构建默认使用 [Omokage 主题和预览](../firmware/omokage/README.md)。请在构建主机安装 Pillow（Arch 的 `python-pillow`，Debian 的 `python3-pil`）。如需原版卡片菜单，构建前执行 `export ERHAI_PICKER=stock`。主题编译进 UniXNU，预构建 EFI 不会换肤。已安装设备不要为换肤重新分区。

只启动 Arch 请用[单系统流程](unixnu-linux.md)，保留 Android 且无需 macOS 请用[双系统流程](unixnu-dual.md)。四种模式共用[根文件系统制作步骤](#准备-arch-根文件系统)，安装包、工作目录与分区计划各自独立。

适用于 OnePlus Pad 2 Pro OPD2413 的 `linux-macos` 和 `android-linux-macos` 布局。上游安装器负责 Stage 0、macOS 和 ESP。Arch 桌面版使用 Phonewave ARM64 rootfs 和 [Arch Linux ARM 官方 Mesa](desktop.md#erhai-graphics)，从 `linux_rootfs` 的 ext4 读取 `vmlinuz`、`initrd.img`、`dtb` 和 `cmdline`。本分支的真机启动与切换待验收。

## 平板端自动安装

**实验版，仅限国行 OPD2413，未实机验证。全新安装会重新分区并清空数据，包括原有 Arch、Android 和 macOS。** 已安装系统请看[保留数据升级](#增量升级-macos-和-unixnu)。不含 macOS 的布局仍使用电脑端流程。

1. 备份到设备外，确认已解锁、原厂 C.34、活动槽 A、电量充足并接电。按下文[全新安装前检查](#全新安装前检查)核对快照状态，非 `none` 时停止。准备能访问 GitHub Releases 和 Apple 下载服务的 Wi-Fi。
2. 从[同一个预发布版本](https://github.com/shaklow/arch-erhai/releases/tag/tablet-v0.14.0-1)下载 `installer.img` 和 `SHA256SUMS`。其余附件由平板按需下载。在只有这一台设备的 bootloader fastboot 环境下运行以下命令，校验失败时停止。

```bash
grep '  installer.img$' SHA256SUMS | sha256sum --check --strict - && fastboot boot installer.img
```

3. 在平板连接 Wi-Fi，选择 **Arch Linux + macOS** 或 **Android + Arch Linux + macOS**。核对容量和清除范围后再长按确认。安装器在改写 GPT 前下载并校验 Arch，自动格式化新建的 `linux_rootfs`，部署 Denial 桌面、内核、固件和启动文件，写入本机 PARTUUID，再组装 macOS。不要将安装镜像刷到 boot 分区。
4. 安装完成后从 Omokage 选择 Arch Linux，按 Phonewave 向导创建用户。**到此为止，不要再执行下面的电脑制包和 rootfs 刷写命令。** 进入系统后按[真机验收](#真机验收)检查启动计数。
5. 中断后保留原镜像和日志，重新临时启动同一版本，按提示继续。不要改用其他版本或重选全新安装绕过校验。ESP 中的 `EFI/erhai-installer/arch-install-state.json` 仅作安装记录。恢复备份和日志在同目录，请勿公开。

平板菜单“安装与更新”依赖配套 ESP 环境。更新 macOS 或仅重装 macOS 均不会重新部署 Arch，后者会清除 macOS 数据。日常 Arch 更新使用 `sudo pacman -Syu`。上游原版镜像和仅应用电脑端补丁的构建均不含本项目的自动部署模块。

## 电脑端安装

## 准备上游安装包

**所有新装模式都使用单一 ext4 根分区。** 两种含 macOS 的布局都将上游的 `linux_rootfs` 与 `linux_data` 预算合并。使用相同容量参数时，ESP、NVRAM 与 macOS 的起止位置保持不变，分区编号会改变。已有双分区设备不会自动合并。不要删除分区或在已有系统上运行全新安装流程。

两种含 macOS 的布局都必须使用本项目适配的安装器。准备补丁目录需要 Git 和 jq。构建还需按上游说明准备 Apple 输入和工具链，Linux 主机需可用的 Docker、KVM 和充足磁盘空间。设置 `ARCH_ERHAI` 为本仓库绝对路径。以下脚本从 sources.lock 读取版本，克隆到全新目录，校验提交并应用[单根分区补丁](../patches/unixnu/0001-single-linux-rootfs.patch)。补丁失败时停止，不要继续安装。保留此目录用于恢复和增量升级。不含 macOS 的两种布局另见各自的安装指南。

```bash
MACOS_PROJECT="$HOME/unixnu-arch-v0.17.0"
"$ARCH_ERHAI/scripts/prepare-unixnu.sh" "$MACOS_PROJECT" || exit 1
cd "$MACOS_PROJECT"
```

使用上游 macOS `v0.17.0` 的固定提交 `8ba1bacd308cd8c9f370867ffa0f331450a854c4`，按上游说明执行 `tools/build bundle`，根据下表选择布局。为保留 Arch Advanced 菜单，使用补丁源码和 `--from-source`，不要使用上游 `--prebuilt auto` 的原版固件。构建需准备对应的 Xcode SDK 和 KDK。12 GB 和 16 GB 机型共用启动时生成内存表的固件，构建时无需连接设备。构建时必须按设备容量选择 `--disk-gib 256` 或 `--disk-gib 512`（默认 512）。安装器直接读取设备几何信息，不接受 `--disk-gib`。构建和安装的 Android、Linux 容量参数须一致。省略 Linux 容量时沿用上游的对半分配。根分区至少 68 GiB，还需为 macOS 分区保留至少 64 GiB 并容纳构建的系统盘。请从此目录执行 `tools/install`，不要使用原版安装器。`ARCH_ERHAI` 和 `BUNDLE` 分别指向本仓库检出目录和构建产出的私人安装包目录。 [上游构建说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/docs/BUILD.md) · [上游安装说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/docs/INSTALL.md)

### 可选的免编译模式

上游已在 v0.13.1 修复 [#396](https://github.com/yzddmr6/onepluspad-2pro-macos/issues/396)。仍需通过本版预构建清单校验，若提示 `drivers: mismatch` 请停止。

上游提供预编译组件。使用原版固件时，菜单提供 Arch Linux 和 fallback 两个固定入口，分别指向默认和备用系列，只有一个系列时启动同一内核。没有 Arch Advanced 子菜单。仍需在 Linux 主机上使用 KVM、获取 Apple 系统文件并组装私人安装包，无需 Xcode、KDK 或 Docker。

上游清单匹配后，可用以下命令**替换**上面的准备步骤。此模式仅应用单根分区补丁。全新安装和更新都要保持所选固件模式。

```bash
MACOS_PROJECT="$HOME/unixnu-arch-prebuilt-v0.17.0"
"$ARCH_ERHAI/scripts/prepare-unixnu.sh" --prebuilt "$MACOS_PROJECT" || exit 1
cd "$MACOS_PROJECT" || exit 1
```

将下方 `tools/build bundle` 命令中的 `--from-source` 替换为 `--prebuilt auto`，保留容量、布局和写入 Arch 菜单的步骤。不要在已应用 Arch Advanced 补丁的目录中使用上游预构建组件。

## 全新安装前检查

在 Linux 主机上准备 e2fsprogs、C 编译器和 libext2fs 开发文件（Debian/Ubuntu 安装 `e2fsprogs gcc libext2fs-dev`，Arch 安装 `e2fsprogs gcc`）。输出目录所在文件系统需支持运行临时程序。使用本版 `prepare-unixnu.sh` 在新目录准备补丁安装器，旧检出不会自动更新。

平板进入 bootloader fastboot 后先执行 `fastboot -s "$DEVICE_SERIAL" getvar snapshot-update-status`。四种全新安装流程都要求返回 `none`。若为 `merging`、`snapshotted` 或无法查询，先停止。原分区未改动时，按原厂方式完成 Android 更新和合并，再次检查。安装器不会执行 `snapshot-update cancel`，在合并期间取消可能导致 Android 无法启动。

**旧安装流程若已改写 GPT、暂存 RAM 安装器，并在 erase userdata 遭拒**，不要重跑全新安装或强行启动原系统。先保留原始备份、同一 bundle 和完整工作目录，核对设备、GPT 和快照状态。仅针对含 macOS 的全新安装，状态恢复为 none 后，从原匹配补丁目录预览：

```bash
resume_args=(--serial "$DEVICE_SERIAL" --bundle "$BUNDLE" --work "$INSTALL_WORK")
python3 tools/install resume "${resume_args[@]}"
```

确认备份完整、安装器认可当前布局且仍接受清除 Android 数据时，才执行 `python3 tools/install resume "${resume_args[@]}" --erase-android`。空的 completed 列表不能单独证明可恢复。此命令不适用于保留数据的重装、系统更新或下文的 Arch 分片续刷。

## 选择安装布局

**全新安装会清空用户数据。** 先备份个人资料、原厂镜像和恢复所需的文件。两种布局都默认启动 macOS，菜单等待 3 秒。安装多个内核时可进入 Arch Advanced。

| 系统 | `LAYOUT` | Android 相关差异 |
| --- | --- | --- |
| Arch + macOS | `linux-macos` | Stage 0 不嵌入 Android 内核，菜单没有 Android。保留原厂固件分区和默认 16 GiB 的 `userdata` 占位。 |
| Android + Arch + macOS | `android-linux-macos` | 保留 Android 启动入口，示例分配 64 GiB 给 Android。 |

以下为 256 GB 设备、Arch 72 GiB 的 Bash 示例。先按上游说明准备私人输入并设置 `DEVICE_SERIAL`、`INPUTS`、`BUILD_DIR` 和全新的 `INSTALL_WORK`。512 GB 设备修改 `--disk-gib`。**只选择一条布局命令**，后续使用同一终端。需要 Android 时改用第二行。

```bash
LAYOUT=linux-macos
# LAYOUT=android-linux-macos
cd "$MACOS_PROJECT" || exit 1
allocation=(--layout "$LAYOUT" --linux-gib 72)
if [[ $LAYOUT == android-linux-macos ]]; then allocation+=(--android-gib 64); fi
python3 tools/build bundle --inputs "$INPUTS" --output "$BUILD_DIR" \
  --from-source --disk-gib 256 "${allocation[@]}" || exit 1
BUNDLE="$BUILD_DIR/bundle-$LAYOUT"
python3 "$ARCH_ERHAI/scripts/stage-unixnu-menu.py" --layout "$LAYOUT" "$BUNDLE" || exit 1
install_args=(--serial "$DEVICE_SERIAL" --bundle "$BUNDLE" --work "$INSTALL_WORK" "${allocation[@]}")
python3 tools/install install "${install_args[@]}"
```

最后一条命令仅预览。核对 GPT 中只有一个 `linux_rootfs`，其后依次是 `macos_esp`、`macos_nvram` 和 `macos`。上游原版文档中的固定 60 GiB 根分区、单独刷写 `linux_data` 及 Ubuntu 启动文件步骤不适用于本布局。

脚本为安装包添加 `unixnu-arch.toml` 并更新对应的文件校验记录。上游安装器在临时 macOS 启动验证结束后将该菜单写到 ESP 的 `EFI/UniXNU/unixnu.toml`。安装完成前使用同一个安装包和工作目录续跑。

**仅限全新安装。执行会重新分区，清空 Android、Linux 和 macOS 数据。** 先单独备份个人资料和原厂镜像。确认序列号、容量、预览计划以及 8 MiB 的 `macos_nvram`。已有系统需要升级时直接看[增量升级](#增量升级-macos-和-unixnu)。

```bash
python3 tools/install install "${install_args[@]}" --erase-android
```

仅在安装成功后读取本次安装分配的 PARTUUID。保留完整工作目录和安装包。

```bash
PARTUUID=$(python3 - "$INSTALL_WORK/install-state.json" "$LAYOUT" <<'PY'
import json
import sys
with open(sys.argv[1]) as state_file:
    state = json.load(state_file)
assert state['layout'] == sys.argv[2] and sys.argv[2] in ('linux-macos', 'android-linux-macos')
assert 'flash-boot:boot_a' in state['completed']
[root] = [part for part in state['table']['parts'] if part['name'] == 'linux_rootfs']
print(root['guid'].lower())
PY
) || exit 1
```

## 准备 Arch 根文件系统

在 aarch64 Arch Linux ARM 主机上设置本机的 `ARCH_ERHAI` 与安装器生成的 `PARTUUID`。准备验证过的 [Denial rootfs](desktop.md#verified-arm64-artifacts) 或 [最小 rootfs](../README.md#build-the-minimal-root-filesystem)。本分支使用[多内核包](kernel-series.md)。以下默认快充方案仅用于 [C.34 QBG](charging.md)。从同一次 [ARM64 打包](https://github.com/shaklow/arch-erhai/actions/workflows/build-kernel.yml?query=branch%3Aarch-erhai-unixnu) 获取固定名主力包及引导工具。从 myarchrepo 下载并验证 [erhai-firmware](package-migration.md#current-phonewave-packages)。主机需要 arch-install-scripts、mkinitcpio、e2fsprogs、Python 3 和 zstd。

以下示例使用全新的 Phonewave rootfs。`ROOTFS` 为已校验的归档路径，`BOOT_PKG`、`SWITCH_PKG`、`KERNEL_PKG`、`FIRMWARE_PKG` 分别指向已验证的 `erhai-boot`、`erhai-boot-switch >= 0.14.0`、`linux-erhai` 实体包和签名的 `erhai-firmware` 包。先在主机校验下载包和签名，仅复制包文件。以下步骤会访问软件源。最小版省略 `--profile phonewave`。60 GiB 是基础镜像的逻辑大小。刷写前在 Linux 主机上使用 GNU coreutils 和 e2fsprogs 扩展临时副本。工作目录需支持稀疏文件和硬链接，并预留副本与输出镜像的空间。

```bash
IMAGE="$PWD/arch-linux_rootfs.ext4"
ROOT=$(mktemp -d)
sudo "$ARCH_ERHAI/scripts/build-image.sh" "$ROOTFS" "$IMAGE" 60G --profile phonewave
sudo mount -o loop "$IMAGE" "$ROOT" || exit 1
sudo install -d "$ROOT/root/erhai-packages"
sudo install -m644 -t "$ROOT/root/erhai-packages" "$BOOT_PKG" "$SWITCH_PKG" "$KERNEL_PKG" "$FIRMWARE_PKG"
sudo arch-chroot "$ROOT" pacman-key --init
sudo arch-chroot "$ROOT" pacman-key --populate archlinuxarm
if sudo test -f "$ROOT/usr/share/erhai/myarchrepo.asc"; then
    sudo arch-chroot "$ROOT" pacman-key --add /usr/share/erhai/myarchrepo.asc /usr/share/phonewave-system/denial-repo-key.asc
    sudo arch-chroot "$ROOT" pacman-key --lsign-key 38E378A8C6A8B675A7409D975E6CB40C1A5C6EF8 AE4108FA5E91E26BE0EE331E0F5B3AD16E023091
    sudo arch-chroot "$ROOT" pacman-conf --repo-list
fi
sudo arch-chroot "$ROOT" pacman -Syu --needed python mkinitcpio systemd-ukify
sudo arch-chroot "$ROOT" bash -c 'pacman -U /root/erhai-packages/*.pkg.tar.*'
```

Phonewave 版使用 `[myarchrepo]`、`[denial]`、`[denial-phone]` 和 Arch Linux ARM 源。新装后使用官方首次开机向导创建用户，不要预建普通账户。最小版需在卸载前自行创建登录用户并设置密码。最小版默认没有项目源，若要自动跟踪内核，需先配置签名源。不要在旧版 SDDM 系统上直接打开手机源。请保留完整的旧 rootfs 备份，内核回退入口无法回滚用户空间。

Phonewave 版已集成音频、传感器和蓝牙适配。不要安装旧版 erhai-audio、erhai-sensors 或 erhai-steinerd。若 EFI 没有提供 Android 槽位信息且 Android 在 B 槽，写入 `_b` 到镜像内的 `/etc/erhai/android-slot`。参考[设备适配和更新](desktop.md#rolling-updates)。

首次写入启动文件前执行以下命令。

```bash
release=$(sed -n 's/^_release=//p' "$ARCH_ERHAI/packages/linux-erhai/PKGBUILD")
sudo test -s "$ROOT/usr/lib/erhai/kernels/$release/kernelrelease" || exit 1
boot_tool="$ARCH_ERHAI/packages/erhai-boot/erhai-boot"
sudo test "$(sudo cat "$ROOT/usr/lib/erhai/series/linux-erhai")" = "$release" || exit 1
sudo test ! -e "$ROOT/usr/lib/erhai/series/linux-erhai-lts" || exit 1
sudo test ! -e "$ROOT/usr/lib/erhai/series/linux-erhai-testing" || exit 1
sudo "$boot_tool" --root "$ROOT" configure-unixnu "$PARTUUID"
sudo arch-chroot "$ROOT" env ERHAI_MODULE_ROOT=/ /usr/lib/erhai/uki/build-initramfs.sh \
  "/usr/lib/erhai/kernels/$release" /root/initramfs-erhai.img --with-firmware
sudo "$boot_tool" --root "$ROOT" publish-split "$release" "$ROOT/root/initramfs-erhai.img"
sudo "$boot_tool" --root "$ROOT" status
sudo rm "$ROOT/root/initramfs-erhai.img"
sudo umount "$ROOT" || exit 1
sudo e2fsck -fn "$IMAGE" || exit 1
```

首次安装的 Arch 只有 Perpetua 内核，默认隐藏高级选项。以下步骤仅用于含 macOS 的两种布局全新安装。仅 Arch 和 Android + Arch请返回各自的 trial 流程。

回到打过补丁的 Linux 安装主机。若跨主机制作，传回未挂载的原始镜像并设置 `IMAGE` 为本机的绝对路径。使用本次安装的 `install-state.json` 和已卸载的 60 GiB 镜像。设置 `DEVICE_SERIAL`，在 bootloader fastboot 中检查设备和分区容量。将输出的十六进制字节数输入下面的提示。工具会检查设备序列号、分区布局、容量和启动文件中的 PARTUUID，再通过 resize2fs 扩容副本、检查文件系统并生成稀疏分片。以下制作命令不会刷机。

```bash
fastboot -s "$DEVICE_SERIAL" getvar partition-size:linux_rootfs
read -r -p 'linux_rootfs 分区字节数（含 0x） ' ROOT_BYTES
SPARSE="$PWD/linux-root.parts"
root_args=(--upstream "$MACOS_PROJECT" --layout "$LAYOUT" --state "$INSTALL_WORK/install-state.json"
  --serial "$DEVICE_SERIAL" --partition-size "$ROOT_BYTES" --output "$SPARSE")
python3 "$ARCH_ERHAI/installer/unixnu_root.py" "${root_args[@]}" --rootfs "$IMAGE" || exit 1
```

### 分片刷写与续刷

默认使用 libext2fs 读取离线 4 KiB ext4 分配位图，仅跳过未分配且全部为零的块。已分配的零块和文件系统末尾无法判断的零块仍写零。跳过空闲空间不保证清除旧介质内容。需要完整覆盖时，在**制作**分片的命令加 `--full-overwrite`，按原始容量写入可能耗时数小时。ESP、NVRAM 和 macOS 的编码不受影响。

每片覆盖完整逻辑地址范围，按 RAW 与 FILL 展开后的合计写入量限制为 1800 MiB。实际文件可能很小，fastboot 仍可能拆成更细的传输。单块 Writing 等待时间长不代表死机，切勿强制重启。输出目录保存所有分片、manifest.json 和 SHA256SUMS。

**以下 --flash 会清空 linux_rootfs。** 仅用于本次全新安装。确认生成的 PARTUUID、序列号和容量符合计划，平板仍处于 bootloader fastboot，未做任何其他分区改动。不要手工逐片擦除或在升级、恢复、保留 Linux 时执行。

```bash
python3 "$ARCH_ERHAI/installer/unixnu_root.py" "${root_args[@]}" --flash
```

首次校验后擦除一次，保存 progress.json，每片收到成功响应后记录进度。若传输中断且该文件存在，保持原平板、安装状态、分区表和输出目录不变，回到 bootloader fastboot，用同一组参数将 `--flash` 替换为 `--resume`。续刷重新检查计划、大小和全部分片，从首个未确认分片开始，不会再次擦除。记录基于 fastboot 确认，不能代替读回验证。中间若曾重分区、擦除或另行写入，请停止，不能复用进度。

初次重启时按住音量键打开 UniXNU，先验证 macOS，三系统还要验证 Android，再选择 **Arch Linux** 验证 Perpetua 内核。

使用 Arch Advanced 固件时，支持的横屏模式使用上游图形菜单（含触控选择），单个内核时只显示 Arch Linux，多个系列时增加 Arch Advanced。内核子菜单使用英文系列名称。菜单默认记住上次交互启动的顶层系统（`macos`、`linux` 或 `android`，写入 `macos_nvram` 末尾两个 CRC32 轮换槽，与开头启动守卫槽隔离；不记录 `installer`/`reset`/`fastboot` 等工具项）。从 `Arch Advanced` 选定任意内核系列也会将顶层默认记为 `linux`，具体默认内核系列仍由 `erhai-boot` 控制；`boot-switch next <os>` 保持一次性生效，不覆盖已记住的默认系统。

## 更新内核与回退

请阅读[多内核管理与恢复](kernel-series.md)。同系列更新覆盖旧版本，回退需提前安装独立的内核系列。默认快充内核和备用 `linux-erhai-lts` 都在主源。请在更新后运行 `sudo erhai-boot verify`，钩子失败时保持开机并修复。

`linux-macos` 只能在 Arch 与 macOS 之间切换，不能请求 Android。未保存过上次选择（或已保存系统被卸载）时，菜单回退到 `unixnu.toml` 的 `default`（可在 Arch 中用 `sudo boot-switch default linux` 调整）。从 Arch 可用 `sudo boot-switch list` 查看已安装系统。`sudo boot-switch next macos`、`sudo boot-switch next android` 和 `sudo boot-switch next menu` 设置下次启动并重启，其中 Android 仅适用于三系统。macOS 上使用上游 `boot-switch next linux` 返回 Arch。UniXNU 检查 `linux` 项的四个启动文件，并通过设备树将检测结果传给系统。安装多个内核时可从 Arch Advanced 选择另一系列。切换工具经由内核的 NVMEM sysfs 访问 PMIC SDAM2。先用 `sudo boot-switch dump` 和 `sudo boot-switch boot-stage` 确认能读取信箱和诊断状态，再验证暖重启切换。`erhai-boot-switch >= 0.15.0-2` 默认在 `multi-user.target` 启用 `erhai-boot-healthy.service`，在根分区可写、非救援模式、`systemd-user-sessions.service` 就绪且至少一个通用访问/桌面服务（`sshd.service`、`denial.service`、`umbriel-session.service`、`display-manager.service` 或 `getty@tty1.service`）稳定运行 15 秒后自动执行 `boot-switch clear-attempts`（可通过 `/etc/erhai/boot-healthy.conf` 自定义 `units=`、`any_units=`、`settle=`）。

## 增量升级 macOS 和 UniXNU

### 平板端免电脑准备新版安装器（`erhai-boot update`）

`erhai-boot >= 0.3.0-3` 提供 `sudo erhai-boot update`（支持 `--check`、`-y/--yes`、`--reboot`、`--tag`、`--image`、`--proxy`、`--force`）：自动查询 `shaklow/arch-erhai` 最新的 `tablet-v*` 发布，并在确认后下载并校验 `SHA256SUMS` 与 `installer.img` 内部摘要，原子解包 `Image`、`initramfs.img`、`erhai.dtb`、`cmdline` 到与 v0.17.0 对齐的版本目录 `macos_esp:/EFI/erhai-installer/<version>-<8hex>/`，自动新增或就地更新 `macos_esp:/EFI/UniXNU/unixnu.toml` 的 `Install and update` 条目并清理旧版本目录（保留 `backup/` 与 `work/`）。完成后重启，在 UniXNU 菜单选择 `Install and update` 即可直接在平板上执行更新，无需连接电脑 `fastboot boot`。

### 从 v0.13.x 用电脑升级

**先备份所有系统的数据、原安装包和工作目录。** 用上方 v0.17.0 补丁源码构建相同布局、容量的完整包，跳过全新安装、分区及 Arch 刷写。旧双分区保留原状。按[上游更新说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.17.0/docs/BUILD.md#从电脑升级)运行下方预览。v0.13.x 的 ESP 缺少平板更新所需的扫描记录。**不要选平板“重装 macOS”，也不要用 `install --keep-android-linux`，两者都会清空 macOS 数据。**

核对 Installed、Candidate、System 和 boot_a。更换系统时仅替换 APFS System 与 Preboot，保留 Data，容器需约 20 GiB 可用空间，主机还需容纳 disk.sparse。若出现 GPT、Android、Arch 或 Data 擦写计划，立即停止。v0.12.x 或更早版本未经本项目验证，不要套用此升级路径。

新版用 `macos_nvram` 保存启动失败次数，PMIC 信箱仍用于一次性切换。升级前准备好 `erhai-boot-switch >= 0.14.0`，升级后在 Arch 核对版本并按下文验收。仅更新 Arch 软件包不会升级引导固件。

### 电脑端更新命令

使用与目标版本匹配的补丁安装器和同布局安装包，设置 `NEW_BUNDLE` 和独立的 `UPDATE_WORK`。先备份并预览。安装器会检查系统盘输入和启动镜像，更新可能重写 boot_a 和 ESP 启动组件。兼容更新保留用户数据和原有菜单。

不要通过增量更新添加或移除 Android。两个布局的 GPT 分区名相同，启动镜像不同。升级可用同布局完整包，或在构建时加 `--update-only` 生成 `update-<布局>` 增量包。增量包只用于 `tools/install update`，不要对它执行菜单写入脚本，也不要传 `--installer-image`。需要 Arch Advanced 子菜单时须从带有菜单补丁的源码构建，避免更新覆盖内核选择功能。

```bash
cd "$MACOS_PROJECT" || exit 1
update_args=(--serial "$DEVICE_SERIAL" --bundle "$NEW_BUNDLE" --work "$UPDATE_WORK")
python3 tools/install update "${update_args[@]}"
```

仅在版本、设备和计划都正确且备份完整时执行 `python3 tools/install update "${update_args[@]}" --execute`。更新不传分区容量参数。不要使用 `--erase-android`。保留 `$UPDATE_WORK/update-backup`。若安装器拒绝当前布局或启动镜像，停止操作，切勿用全新安装绕过检查。

## SSH

新构建的 Phonewave 镜像随系统启动 `sshd.service`，沿用上游密钥认证。镜像不含主机私钥。首次登录前，先在平板上把自己的公钥加入目标用户的 `~/.ssh/authorized_keys`。无需启用 `sshd.socket`。

旧镜像的屏蔽保存在本机，软件包更新会保留用户的服务设置。先检查 `systemctl is-active sshd.service` 和 `systemctl is-enabled sshd.service`。已运行且已启用的设备无需操作。旧镜像仍有屏蔽时，在本机执行

```sh
sudo systemctl unmask sshd.service sshd.socket
sudo systemctl enable --now sshd.service
systemctl is-active sshd.service
```

## A/B 槽位重试与 UniXNU 启动计数

如果重启几次后活动槽从 A 变为 B，先检查 Android 引导加载器记录的槽位状态。无需重启，在 Arch 里从本仓库根目录执行 `sudo python3 scripts/slot-status.py`。它只读 GPT，按 [Denial 的高通位定义](https://github.com/denialwm/phonewave/blob/main/services/boot/slot-success/slot-success)解析两个 boot 分区。若已在 bootloader fastboot，可查询：

```bash
fastboot getvar current-slot
fastboot getvar slot-successful:a
fastboot getvar slot-retry-count:a
fastboot getvar slot-unbootable:a
```

当 A 槽处于活动状态且未确认成功时，即使 Arch 正常启动，ABL 仍可能扣减重试次数并最终回退到 B。已确认成功的槽不能只看剩余次数。若次数很低，请先备份并停止反复重启，保留这四项输出以及最近刷写或切槽记录。不要用反复切槽、改 GPT 或强制标记成功来掩盖问题。Arch 与其他系统共用引导，默认禁用 Phonewave 的 `slot-success`，避免替未完成启动验证的 Android 更新确认成功。

`erhai-boot-switch >= 0.14.0-2`（当前 `0.17.0-1`）支持 v0.13.x 的 SDAM2 旧计数和 v0.14.0+ 的 NVRAM 记录，并默认启用基于 `sshd.service` 等通用服务的 `erhai-boot-healthy.service` 自动清零。用 `sudo boot-switch dump` 查看 `guard-backend`。有效的新计数优先，旧计数需通过互补字节检查，`empty` 表示没有可识别的活动计数。记录不一致或读取出错时不要强制清除。`clear-attempts` 仅确认 UniXNU 启动，不能设置 A/B 槽成功标志。`guard` 的 `slot` 指冗余记录位置，与 Android 槽无关。

<a id="erhai-slot-success"></a>
### 在 Arch 内确认当前 A/B 槽（可选，待实机验证）

`erhai-overrides 1-8` 起提供 `erhai-slot-success`。更新软件包不会自动写入 GPT，也不会更改 SSH 设置。仅用于已经验证可正常启动的 UniXNU 安装。先备份数据、GPT 和引导分区，保留可用的恢复路径。若保留 Android，先确认它已正常启动、没有待验证的 OTA、快照或恢复任务。检查 misc 不能替代这一步。

```sh
sudo pacman -Syu
pacman -Q erhai-overrides
systemctl is-active sshd.service
sudo erhai-slot-success status
```

若活动槽已显示 `successful=1`，无需手动确认。否则，核对活动槽和启动来源；如果 SSH 未运行、状态不明或检查报错，先停止，保留输出。仅在确认无误后执行

```sh
sudo erhai-slot-success enable
sudo erhai-slot-success status
```

按提示输入当前槽的完整分区名。首次启用会调整本项目的 NoExtract 条目，按需重装 `denial-phone/slot-success`，保留原服务的 mask 和自启链接排除规则。请勿自行解除原服务的屏蔽或直接执行 `slot-success mark`。新服务只在自己的挂载命名空间中使用专用配置，要求 `sshd.service` 活跃，无需启动 Denial 桌面。

首次确认在本次启动内进行。未确认的槽须满足开机满 60 秒、systemd 状态为 running、内核文件校验通过、当前槽和已登记的 UniXNU 引导一致、misc 快照状态通过检查等条件，才调用 Phonewave 的 qbootctl 修改当前槽的 GPT 成功标志并回读。目标为活动槽 `active=1 successful=1 unbootable=0`，无需重置重试次数。已确认的槽跳过写入。

保留 Android 时，快照状态必须为 `NONE`。从 `erhai-overrides 1-9` 起，若 UniXNU 报告仅 Linux（`0x08`）或 Linux + macOS（`0x0c`），且当前槽的 Stage 0 确认不含 Android，也允许以前取消合并后留下的 `CANCELLED`（4）。状态命令仍显示真实值，工具不会清除 misc。未知状态、快照创建中、合并中及待处理的恢复请求仍会阻止确认。

升级 Android 或刷写引导前先执行 `sudo erhai-slot-success disable`。这会停用后续自动确认并删除登记，不回滚 GPT，也不卸载工具。切槽、更换根分区、变更系统组合或当前槽的 boot、init_boot、vendor_boot、vbmeta 后，原登记不再匹配，重新检查后再启用。若确认失败，查看 `sudo journalctl -b -u erhai-slot-success.service`，不要反复重启或强行清除快照。

## 真机验收

记录各系统冷启动、菜单超时及默认项失败后的回退，以及 Arch 对 ext4、设备树、ABL 显示交接、蓝牙和一次性切换的验证。Phonewave 首次桌面检查官方 `mesa` 和 `vulkan-freedreno`。确认根分区与登录正常后，检查 `systemctl status erhai-boot-healthy.service` 是否在稳定运行 15 秒后自动清零（也可手动执行 `sudo boot-switch clear-attempts`），再用 `sudo boot-switch dump` 核对 `guard=` 中 launcher、boot_bin、macos、linux 四项均为零。填写 [硬件验收矩阵](hardware-matrix.md) 并记录结果。
