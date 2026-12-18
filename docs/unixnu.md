# UniXNU 全新三系统安装

只启动 Arch 请用[单系统流程](unixnu-linux.md)，保留 Android 且无需 macOS 请用[双系统流程](unixnu-dual.md)。三种模式共用[根文件系统制作步骤](#准备-arch-根文件系统)，安装包、工作目录与分区计划各自独立。

适用于 OnePlus Pad 2 Pro OPD2413 的 `android-linux-macos` 布局。上游安装器负责 Stage 0、macOS 和 ESP。Arch 桌面版使用 Phonewave ARM64 rootfs 和 mesa-denial，从 `linux_rootfs` 的 ext4 读取 `vmlinuz`、`initrd.img`、`dtb` 和 `cmdline`。本分支的真机启动与切换待验收。

## 准备上游安装包

**所有新装模式都使用单一 ext4 根分区。** 三系统将上游的 `linux_rootfs` 与 `linux_data` 预算合并。使用相同容量参数时，ESP、NVRAM 与 macOS 的起止位置保持不变，分区编号会改变。已有双分区设备不会自动合并。不要删除分区或在已有系统上运行全新安装流程。

三系统必须使用本项目适配的安装器。准备补丁目录需要 Git 和 jq。构建还需按上游说明准备 Apple 输入和工具链，Linux 主机需可用的 Docker、KVM 和充足磁盘空间。设置 `ARCH_ERHAI` 为本仓库绝对路径。以下脚本从 sources.lock 读取版本，克隆到全新目录，校验提交并应用[单根分区补丁](../patches/unixnu/0001-single-linux-rootfs.patch)。补丁失败时停止，不要继续安装。保留此目录用于恢复和增量升级。双系统和单系统仍使用各自说明中的干净上游目录。

```bash
MACOS_PROJECT="$HOME/unixnu-arch-v0.12.2"
"$ARCH_ERHAI/scripts/prepare-unixnu.sh" "$MACOS_PROJECT" || exit 1
cd "$MACOS_PROJECT"
```

使用上游 macOS `v0.12.2` 的固定提交 `eb01b55f4b1e95a787f996349d958971da9a30ec`，按上游说明执行 `tools/build bundle`，选择 `--layout android-linux-macos`。构建时必须按设备容量选择 `--disk-gib 256` 或 `--disk-gib 512`（默认 512）。安装器直接读取设备几何信息，不接受 `--disk-gib`。构建和安装的 Android、Linux 容量参数须一致。省略 Linux 容量时沿用上游的对半分配。根分区至少 68 GiB，还需为 macOS 分区保留至少 64 GiB 并容纳构建的系统盘。请从此目录执行 `tools/install`，不要使用原版安装器。`ARCH_ERHAI` 和 `BUNDLE` 分别指向本仓库检出目录和构建产出的私人安装包目录。 [上游构建说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.12.2/docs/BUILD.md) · [上游安装说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.12.2/docs/INSTALL.md)

下面是 256 GB、Android 64 GiB、Arch 72 GiB 的 Bash 示例。请先按上游说明准备构建环境和私人输入，设置 `INPUTS`、`BUILD_DIR`、`INSTALL_WORK` 为仓库外的绝对路径，`DEVICE_SERIAL` 为目标设备序列号。全新安装使用新的工作目录。构建可能临时启动设备以读取内存映射。每一步失败都应停止。

```bash
cd "$MACOS_PROJECT" || exit 1
allocation=(--layout android-linux-macos --android-gib 64 --linux-gib 72)
python3 tools/build bundle --inputs "$INPUTS" --output "$BUILD_DIR" \
  --serial "$DEVICE_SERIAL" --disk-gib 256 "${allocation[@]}" || exit 1
BUNDLE="$BUILD_DIR/bundle-android-linux-macos"
python3 "$ARCH_ERHAI/scripts/stage-unixnu-menu.py" "$BUNDLE" || exit 1
install_args=(--serial "$DEVICE_SERIAL" --bundle "$BUNDLE" --work "$INSTALL_WORK" "${allocation[@]}")
python3 tools/install install "${install_args[@]}"
```

最后一条命令仅预览。核对 GPT 中只有一个 `linux_rootfs`，其后依次是 `macos_esp`、`macos_nvram` 和 `macos`。上游原版文档中的固定 60 GiB 根分区、单独刷写 `linux_data` 及 Ubuntu 启动文件步骤不适用于本布局。

脚本为安装包添加 `unixnu-arch.toml` 并更新对应的文件校验记录。上游安装器在临时 macOS 启动验证结束后将该菜单写到 ESP 的 `EFI/UniXNU/unixnu.toml`。安装完成前使用同一个安装包和工作目录续跑。

**仅限全新安装。执行会重新分区，清空 Android、Linux 和 macOS 数据。** 先单独备份个人资料和原厂镜像。确认序列号、容量、预览计划以及 8 MiB 的 `macos_nvram`。已有三系统需要升级时直接看[增量升级](#增量升级-macos-和-unixnu)。

```bash
python3 tools/install install "${install_args[@]}" --erase-android
```

仅在安装成功后读取本次安装分配的 PARTUUID。保留完整工作目录和安装包。

```bash
PARTUUID=$(python3 - "$INSTALL_WORK/install-state.json" <<'PY'
import json
import sys
with open(sys.argv[1]) as state_file:
    state = json.load(state_file)
assert state['layout'] == 'android-linux-macos'
assert 'flash-boot:boot_a' in state['completed']
[root] = [part for part in state['table']['parts'] if part['name'] == 'linux_rootfs']
print(root['guid'].lower())
PY
)
```

## 准备 Arch 根文件系统

在 aarch64 Arch Linux ARM 主机上用 Bash 操作。若更换了主机，重新设置本机检出目录 `ARCH_ERHAI` 与安装器生成的 `PARTUUID`。准备验证过的 [Denial rootfs](desktop.md#verified-arm64-artifacts) 或 [最小 rootfs](../README.md#build-the-minimal-root-filesystem)。内核 `7.3.7-perpetua-erhai-4` 已通过 [ARM64 打包和模拟启动文件检查](https://github.com/shaklow/arch-erhai/actions/runs/50045585284)，尚未实机验证。请从签名 ARM64 软件源获取 `erhai-boot-switch`、`erhai-boot` 和对应版本的 Perpetua 内核实体包。如需离线安装，可使用本分支的 ARM64 打包产物。用 v1.0.2 的打包目录构建 `erhai-firmware-local`。主机需要 `arch-install-scripts`、`mkinitcpio`、`e2fsprogs`、Python 3 和 zstd。 [签名 ARM64 软件包](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64) · [离线打包产物](https://github.com/shaklow/arch-erhai/actions/workflows/package-kernel.yml?query=branch%3Aarch-erhai-unixnu) · [内核说明](perpetua.md) · [本地固件构建命令](package-migration.md#current-phonewave-packages)

以下示例使用全新的 Phonewave rootfs。`ROOTFS` 为已校验的归档路径，`BOOT_PKG`、`SWITCH_PKG`、`KERNEL_PKG`、`FIRMWARE_PKG` 分别指向已验证的 `erhai-boot`、`erhai-boot-switch`、`linux-erhai-7.3.7-perpetua-erhai-4` 实体包和私有固件包。先在主机校验下载包和签名，仅复制包文件。以下步骤会访问软件源。最小版省略 `--profile phonewave`。60 GiB 是基础镜像的逻辑大小。刷写前在 Linux 主机上使用 GNU coreutils 和 e2fsprogs 扩展临时副本。工作目录需支持稀疏文件和硬链接，并预留副本与输出镜像的空间。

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
sudo "$boot_tool" --root "$ROOT" configure-unixnu "$PARTUUID"
sudo arch-chroot "$ROOT" env ERHAI_MODULE_ROOT=/ /usr/lib/erhai/uki/build-initramfs.sh \
  "/usr/lib/erhai/kernels/$release" /root/initramfs-erhai.img --with-firmware
sudo "$boot_tool" --root "$ROOT" publish-split "$release" "$ROOT/root/initramfs-erhai.img"
sudo "$boot_tool" --root "$ROOT" status
sudo rm "$ROOT/root/initramfs-erhai.img"
sudo umount "$ROOT" || exit 1
sudo e2fsck -fn "$IMAGE" || exit 1
```

首次安装的 Arch 只有 Perpetua 内核，两个 Arch 菜单项初始都指向它。以下步骤仅用于三系统全新安装。单系统和双系统请返回各自的 trial 流程。

回到打过补丁的 Linux 安装主机。若跨主机制作，传回未挂载的原始镜像并设置 `IMAGE` 为本机的绝对路径。使用本次安装的 `install-state.json` 和已卸载的 60 GiB 镜像。设置 `DEVICE_SERIAL`，在 bootloader fastboot 中检查设备和分区容量。将输出的十六进制字节数输入下面的提示。工具会检查设备序列号、分区布局、容量和两个内核的 PARTUUID，再通过 resize2fs 扩容副本、检查文件系统并生成稀疏镜像。此工具不会刷机。

```bash
fastboot -s "$DEVICE_SERIAL" getvar partition-size:linux_rootfs
read -r -p 'linux_rootfs 分区字节数（含 0x） ' ROOT_BYTES
SPARSE="$PWD/linux_rootfs.img"
python3 "$ARCH_ERHAI/installer/unixnu_root.py" --upstream "$MACOS_PROJECT" \
  --state "$INSTALL_WORK/install-state.json" --serial "$DEVICE_SERIAL" \
  --partition-size "$ROOT_BYTES" --rootfs "$IMAGE" --output "$SPARSE" || exit 1
```

仅在生成成功且输出的 PARTUUID 和容量与目标一致时执行。**这会清空 linux_rootfs。** 不要用于系统更新、恢复或保留已有 Linux 的安装。

```bash
fastboot -s "$DEVICE_SERIAL" erase linux_rootfs &&
  fastboot -s "$DEVICE_SERIAL" -S 256M flash linux_rootfs "$SPARSE"
```

初次重启时按住音量键打开 UniXNU，先验证 Android 和 macOS，再选择 **Arch Linux** 验证 Perpetua 内核。

在支持的横屏图形模式下，`v0.12.2` 默认显示 `picker` 启动菜单。语言按钮可切换中英文，**Arch Linux (fallback)** 仍可从菜单手动选择。

## 更新内核与回退

初次部署只安装内核实体包时，后续新版本会使用不同的包名。为跟踪滚动更新，启用签名软件源后，在 Arch 中安装 `linux-erhai`、`linux-erhai-headers`、`erhai-boot` 和 `erhai-boot-switch`。前两个元包选中当前内核和对应头文件。后续通过 `pacman -Syu` 更新。旧 UKI/rEFInd 系统不能通过更新软件包切换引导。请先备份，再选择适合的[全新安装模式](../README.md#installation-and-status)。使用 `sudo erhai-boot status` 核对 `current` 与 `fallback`。pacman 的安装钩子生成与新内核匹配的 initramfs，校验四个启动文件，并切换 `current`。钩子失败时在当前系统重试 `sudo erhai-boot install RELEASE`。

在已启用签名源且确认当前系统正常启动的 Arch 中运行以下命令。若钩子报错，请先修复再重启。

```bash
sudo pacman -Syu --needed linux-erhai linux-erhai-headers erhai-boot erhai-boot-switch
sudo erhai-boot status
```

内核构建应使用独立的 `KERNELRELEASE` 和对应的版本化包名。pacman 会阻止覆盖或删除菜单仍引用的内核包。

只有安装过第二个不同的内核后，**Arch Linux (fallback)** 才能启动更新前的版本。用 `sudo erhai-boot rollback FAILED_RELEASE FALLBACK_RELEASE` 将其恢复为默认的 Arch 内核。三系统首次安装可从 UniXNU 返回 Android、macOS 或 Fastboot。单、双系统仅选择实际存在的入口。

从 Arch 可用 `sudo boot-switch list` 查看已安装系统，`sudo boot-switch default linux` 持久设置默认项。`sudo boot-switch next macos`、`sudo boot-switch next android` 和 `sudo boot-switch next menu` 设置下次启动并重启。macOS 上使用上游 `boot-switch next linux` 返回 Arch。UniXNU 检查 `linux` 项的四个启动文件，并通过设备树将检测结果传给系统。主入口没有通过检测时，仍可从固件菜单手动选择 **Arch Linux (fallback)**。切换工具经由内核的 NVMEM sysfs 访问 PMIC SDAM2。先用 `sudo boot-switch dump` 和 `sudo boot-switch boot-stage` 确认能读取信箱和诊断状态，再验证暖重启切换。确认成功后，可在运行显示管理器的桌面系统启用 `erhai-boot-healthy.service`，在显示管理器启动后清除尝试计数。

## 增量升级 macOS 和 UniXNU

**单根分区设备必须从上面打过补丁的目录运行 `tools/install update`。** 原版 v0.12.2 会拒绝新布局。补丁仍识别原版双分区三系统，执行 update 时不会合并分区。升级上游版本前需重新适配并通过自动化测试。更新前备份数据，不要重跑全新安装或刷入 Linux 镜像。先预览计划，再按上游说明执行。以安装器的兼容性检查为准。Stage 0 或 UEFI 有变化时，更新可能重写 boot_a。通过后更新 ESP 启动组件，保留 Arch 菜单 `unixnu.toml` 和三系统用户数据。新图形菜单由新版 `UniXNU.efi` 提供。Arch 可继续使用现有内核和 `erhai-boot-switch-0.9.1-1`。 [上游升级说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.12.2/docs/INSTALL.md#升级)

当前补丁仅适配上游预览版 v0.12.2。使用与目标版本匹配的补丁目录与三系统安装包，设置 `NEW_BUNDLE` 和独立的 `UPDATE_WORK`，先执行只读预览。

升级可用同布局完整包，或在构建时加 `--update-only` 生成 `update-1` 增量包。增量包只用于 `tools/install update`，不要对它执行菜单写入脚本，也不要传 `--installer-image`。多内核设备须从带有菜单补丁的源码构建，避免更新覆盖内核选择功能。

```bash
cd "$MACOS_PROJECT" || exit 1
update_args=(--serial "$DEVICE_SERIAL" --bundle "$NEW_BUNDLE" --work "$UPDATE_WORK")
python3 tools/install update "${update_args[@]}"
```

仅在版本、设备和计划都正确且备份完整时执行 `python3 tools/install update "${update_args[@]}" --execute`。更新不传分区容量参数。不要使用 `--erase-android`。保留 `$UPDATE_WORK/update-backup`。若安装器拒绝当前布局或启动镜像，停止操作，切勿用全新安装绕过检查。

## 真机验收

记录三系统冷启动、菜单超时及默认项失败后的回退，以及 Arch 对 ext4、设备树、ABL 显示交接、蓝牙和一次性切换的验证。Phonewave 首次桌面检查使用 `mesa-denial`。确认根分区与登录正常后执行 `sudo boot-switch clear-attempts`，再用 `sudo boot-switch dump` 核对信箱全零。Phonewave 默认不提供 `display-manager.service`，无法依赖图形登录健康服务清零。填写 [硬件验收矩阵](hardware-matrix.md) 并记录结果。当前软件源提供已通过 ARM64 构建和离线包验证的版本。
