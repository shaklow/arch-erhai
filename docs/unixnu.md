# UniXNU 全新三系统安装

只需要 Android 和 Arch 时，请使用[双系统安装流程](unixnu-dual.md)。两套安装包不能混用。

适用于 OnePlus Pad 2 Pro OPD2413 的 `android-linux-macos` 布局。上游安装器负责 Stage 0、macOS 和 ESP。Arch 桌面版使用 Phonewave ARM64 rootfs 和 mesa-denial，从 `linux_rootfs` 的 ext4 读取 `vmlinuz`、`initrd.img`、`dtb` 和 `cmdline`。本分支的真机启动与切换待验收。

## 准备上游安装包

使用上游 macOS `v0.9.1` 的固定提交 `aa23e8882080121b10217f15e56ccbdbbdb60450`，按上游说明执行 `tools/build bundle`，选择 `--layout android-linux-macos`。`ARCH_ERHAI` 和 `BUNDLE` 分别指向本仓库检出目录和构建产出的私人安装包目录。 [上游构建说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.9.1/docs/BUILD.md) · [上游安装说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.9.1/docs/INSTALL.md)

```sh
python3 "$ARCH_ERHAI/scripts/stage-unixnu-menu.py" "$BUNDLE"
```

脚本为安装包添加 `unixnu-arch.toml` 并更新对应的文件校验记录。上游安装器在临时 macOS 启动验证结束后将该菜单写到 ESP 的 `EFI/UniXNU/unixnu.toml`。安装完成前使用同一个安装包和工作目录续跑。

以下为全新安装流程。先单独备份 Android、Arch 和 macOS 的用户数据，再按上游说明预览安装，核对序列号和包含 8 MiB `macos_nvram` 的新布局。全新安装会重新分区并清空现有 Android 用户数据。成功后，从本次安装的工作目录读取新 `linux_rootfs` 的 PARTUUID。已有三系统请先查阅[增量升级](#增量升级-macos-和-unixnu)。

```sh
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

在 aarch64 Arch Linux ARM 主机上操作。准备验证过的 [Denial rootfs](desktop.md#verified-arm64-artifacts) 或 [最小 rootfs](../README.md#build-the-minimal-root-filesystem)。内核 `7.3.7-perpetua-erhai-1` 已通过 [ARM64 打包和模拟启动文件检查](https://github.com/shaklow/arch-erhai/actions/runs/49089702893)，尚未实机验证。请从签名 ARM64 软件源获取 `erhai-boot-switch`、`erhai-boot` 和对应版本的 Perpetua 内核实体包。如需离线安装，可使用本分支的 ARM64 打包产物。用 v1.0.2 的打包目录构建 `erhai-firmware-local`。主机需要 `arch-install-scripts`、`mkinitcpio`、`e2fsprogs`、Python 3 和 zstd。 [签名 ARM64 软件包](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64) · [离线打包产物](https://github.com/shaklow/arch-erhai/actions/workflows/package-kernel.yml?query=branch%3Aarch-erhai-unixnu) · [内核说明](perpetua.md) · [本地固件](package-migration.md)

以下示例使用全新的 Phonewave rootfs。`ROOTFS` 为已校验的归档路径，四个 `*_PKG` 变量为已核对的包路径。最小版省略 `--profile phonewave`。60 GiB 对应上游固定的 Linux 系统分区。

```sh
IMAGE="$PWD/arch-linux_rootfs.ext4"
ROOT=$(mktemp -d)
sudo "$ARCH_ERHAI/scripts/build-image.sh" "$ROOTFS" "$IMAGE" 60G --profile phonewave
sudo mount -o loop "$IMAGE" "$ROOT"
sudo install -d "$ROOT/root/erhai-packages"
sudo install -m644 -t "$ROOT/root/erhai-packages" "$BOOT_PKG" "$SWITCH_PKG" "$KERNEL_PKG" "$FIRMWARE_PKG"
sudo arch-chroot "$ROOT" pacman-key --init
sudo arch-chroot "$ROOT" pacman-key --populate archlinuxarm
if [[ -f "$ROOT/usr/share/erhai/myarchrepo.asc" ]]; then
    sudo arch-chroot "$ROOT" pacman-key --add /usr/share/erhai/myarchrepo.asc /usr/share/phonewave-system/denial-repo-key.asc
    sudo arch-chroot "$ROOT" pacman-key --lsign-key 38E378A8C6A8B675A7409D975E6CB40C1A5C6EF8 AE4108FA5E91E26BE0EE331E0F5B3AD16E023091
    sudo arch-chroot "$ROOT" pacman-conf --repo-list
fi
sudo arch-chroot "$ROOT" pacman -Syu --needed python mkinitcpio systemd-ukify
sudo arch-chroot "$ROOT" bash -c 'pacman -U /root/erhai-packages/*.pkg.tar.*'
```

新版使用 `[myarchrepo]`、`[denial]`、`[denial-phone]` 和 Arch Linux ARM 源。新装后使用官方首次开机向导创建用户，不要预建普通账户。仅最小版需自行创建登录用户。不要在旧版 SDDM 系统上直接打开手机源。请保留完整的旧 rootfs 备份，内核回退入口无法回滚用户空间。

Phonewave 版已集成音频、传感器和蓝牙适配。不要安装旧版 erhai-audio、erhai-sensors 或 erhai-steinerd。若 EFI 没有提供 Android 槽位信息且 Android 在 B 槽，写入 `_b` 到镜像内的 `/etc/erhai/android-slot`。参考[设备适配和更新](desktop.md#rolling-updates)。

首次写入启动文件前执行以下命令。

```sh
release=$(sed -n 's/^_release=//p' "$ARCH_ERHAI/packages/linux-erhai/PKGBUILD")
sudo test -s "$ROOT/usr/lib/erhai/kernels/$release/kernelrelease" || exit 1
boot_tool="$ARCH_ERHAI/packages/erhai-boot/erhai-boot"
sudo "$boot_tool" --root "$ROOT" configure-unixnu "$PARTUUID"
sudo arch-chroot "$ROOT" env ERHAI_MODULE_ROOT=/ /usr/lib/erhai/uki/build-initramfs.sh \
  "/usr/lib/erhai/kernels/$release" /root/initramfs-erhai.img --with-firmware
sudo "$boot_tool" --root "$ROOT" publish-split "$release" "$ROOT/root/initramfs-erhai.img"
sudo "$boot_tool" --root "$ROOT" status
sudo rm "$ROOT/root/initramfs-erhai.img"
sudo umount "$ROOT"
sudo e2fsck -fn "$IMAGE"
```

首次安装的 Arch 只有 Perpetua 内核，两个 Arch 菜单项初始都指向它。卸载镜像后，使用上游稀疏镜像转换器。`MACOS_PROJECT` 为上游检出目录，`DEVICE_SERIAL` 为已经核对的平板 fastboot 序列号。

```sh
python3 - "$MACOS_PROJECT" "$IMAGE" "$PWD/linux_rootfs.img" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + '/tools/installer')
from sparse import encode
print(encode(sys.argv[2], sys.argv[3]))
PY
fastboot -s "$DEVICE_SERIAL" getvar partition-size:linux_rootfs
```

核对分区大小为 `0xf00000000`（60 GiB），再按上游安装的 Linux 步骤擦除并刷入指定设备的 `linux_rootfs`。

```sh
fastboot -s "$DEVICE_SERIAL" erase linux_rootfs
fastboot -s "$DEVICE_SERIAL" -S 256M flash linux_rootfs "$PWD/linux_rootfs.img"
```

`linux_data` 可留作后续手动配置的 Linux 数据分区。初次重启时按住音量键打开 UniXNU，先验证 Android 和 macOS，再选择 **Arch Linux** 验证 Perpetua 内核。

在支持的横屏图形模式下，`v0.9.1` 默认显示 `picker` 启动菜单。语言按钮可切换中英文，**Arch Linux (fallback)** 仍可从菜单手动选择。

## 更新内核与回退

启用签名软件源后，在 Arch 中安装 `linux-erhai`、`linux-erhai-headers`、`erhai-boot` 和 `erhai-boot-switch`。前两个元包选中当前内核和对应头文件。后续通过 `pacman -Syu` 更新。旧 UKI/rEFInd 安装需要按本指南配置 UniXNU 三系统布局。使用 `sudo erhai-boot status` 核对 `current` 与 `fallback`。pacman 的安装钩子生成与新内核匹配的 initramfs，校验四个启动文件，并切换 `current`。钩子失败时在当前系统重试 `sudo erhai-boot install RELEASE`。

内核构建应使用独立的 `KERNELRELEASE` 和对应的版本化包名。pacman 会阻止覆盖或删除菜单仍引用的内核包。

只有安装过第二个不同的内核后，**Arch Linux (fallback)** 才能启动更新前的版本。用 `sudo erhai-boot rollback FAILED_RELEASE FALLBACK_RELEASE` 将其恢复为默认的 Arch 内核。首次安装可从 UniXNU 返回 Android、macOS 或 Fastboot。

从 Arch 可用 `sudo boot-switch list` 查看已安装系统，`sudo boot-switch default linux` 持久设置默认项。`sudo boot-switch next macos`、`sudo boot-switch next android` 和 `sudo boot-switch next menu` 设置下次启动并重启。macOS 上使用上游 `boot-switch next linux` 返回 Arch。UniXNU 检查 `linux` 项的四个启动文件，并通过设备树将检测结果传给系统。主入口没有通过检测时，仍可从固件菜单手动选择 **Arch Linux (fallback)**。切换工具经由内核的 NVMEM sysfs 访问 PMIC SDAM2。先用 `sudo boot-switch dump` 和 `sudo boot-switch boot-stage` 确认能读取信箱和诊断状态，再验证暖重启切换。确认成功后，可在运行显示管理器的桌面系统启用 `erhai-boot-healthy.service`，在显示管理器启动后清除尝试计数。

## 增量升级 macOS 和 UniXNU

已安装 macOS 的设备可用 `v0.9.1` 安装包运行上游 `tools/install update`。先预览计划，再按上游说明执行。以安装器的兼容性检查为准。Stage 0 或 UEFI 有变化时，更新可能重写 boot_a。通过后更新 ESP 启动组件，保留 Arch 菜单 `unixnu.toml` 和三系统用户数据。新图形菜单由新版 `UniXNU.efi` 提供。Arch 可继续使用现有内核和 `erhai-boot-switch-0.9.1-1`。 [上游升级说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.9.1/docs/INSTALL.md#升级)

## 真机验收

记录三系统冷启动、菜单超时及默认项失败后的回退，以及 Arch 对 ext4、设备树、ABL 显示交接、蓝牙和一次性切换的验证。首次桌面检查使用官方 Mesa。填写 [硬件验收矩阵](hardware-matrix.md) 并记录结果。当前软件源提供已通过 ARM64 构建和离线包验证的版本。
