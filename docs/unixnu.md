# UniXNU 全新三系统安装

适用于 OnePlus Pad 2 Pro OPD2413 的 `android-linux-macos` 布局。上游安装器负责 Stage 0、macOS 和 ESP。Arch 使用现有 ARM64 rootfs 和官方 Mesa，从 `linux_rootfs` 的 ext4 读取 `vmlinuz`、`initrd.img`、`dtb` 和 `cmdline`。本分支的真机启动与切换待验收。

## 准备上游安装包

使用上游 macOS `0.5.0` 的固定提交 `1027e2fe9a0ae000de85d42c9d4f9ab8c57816e8`，按上游说明执行 `tools/build bundle`，选择 `--layout android-linux-macos`。`ARCH_ERHAI` 和 `BUNDLE` 分别指向本仓库检出目录和构建产出的私人安装包目录。 [上游构建说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/1027e2fe9a0ae000de85d42c9d4f9ab8c57816e8/docs/BUILD.md) · [上游安装说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/1027e2fe9a0ae000de85d42c9d4f9ab8c57816e8/docs/INSTALL.md)

```sh
python3 "$ARCH_ERHAI/scripts/stage-unixnu-menu.py" "$BUNDLE"
```

脚本为安装包添加 `unixnu-arch.toml` 并更新对应的文件校验记录。上游安装器在临时 macOS 启动验证结束后将该菜单写到 ESP 的 `EFI/UniXNU/unixnu.toml`。安装完成前使用同一个安装包和工作目录续跑。

先备份设备数据，再按上游说明预览安装，核对序列号和新布局。确认后才执行上游全新安装。它会重新分区并清空现有 Android 用户数据。成功后，从本次安装的工作目录读取新 `linux_rootfs` 的 PARTUUID。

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

在 aarch64 Arch Linux ARM 主机上操作。准备验证过的 [Denial rootfs](desktop.md#verified-arm64-artifacts) 或 [最小 rootfs](../README.md#build-the-minimal-root-filesystem)，从分支的 Actions 下载 `erhai-boot`、`erhai-boot-switch` 以及 7.4 内核和 headers。归档 ZIP 的 SHA-256 为 `5cdaad716e62c102e353ee46a73a23ebb0477d4202aa4c0e0a6909359ab9bb8f`。初次启动使用 `my-arch-repo` 的版本化 `linux-erhai-7.2.15-erhai-dev-arch-erhai` 内核，另按 7.4 硬件来源构建 `erhai-firmware-local`。主机需要 `arch-install-scripts`、`mkinitcpio`、`e2fsprogs`、Python 3 和 zstd。 [已验证的 ARM64 包](https://github.com/shaklow/arch-erhai/actions/runs/47631358859/artifacts/15979772705) · [本地固件](package-migration.md) · [签名软件源](https://github.com/shaklow/my-arch-repo)

以下示例使用 Denial rootfs。`ROOTFS` 为已校验的归档路径，四个 `*_PKG` 变量为已核对的包路径。最小版省略 `--profile denial`。60 GiB 对应上游固定的 Linux 系统分区。

```sh
IMAGE="$PWD/arch-linux_rootfs.ext4"
ROOT=$(mktemp -d)
sudo "$ARCH_ERHAI/scripts/build-image.sh" "$ROOTFS" "$IMAGE" 60G --profile denial
sudo mount -o loop "$IMAGE" "$ROOT"
sudo install -d "$ROOT/root/erhai-packages"
sudo install -m644 -t "$ROOT/root/erhai-packages" "$BOOT_PKG" "$SWITCH_PKG" "$BASE_KERNEL_PKG" "$FIRMWARE_PKG"
sudo arch-chroot "$ROOT" pacman-key --init
sudo arch-chroot "$ROOT" pacman-key --populate archlinuxarm
sudo arch-chroot "$ROOT" pacman -Syu --needed python mkinitcpio systemd-ukify
sudo arch-chroot "$ROOT" bash -c 'pacman -U /root/erhai-packages/*.pkg.tar.*'
```

先在镜像中设置一个可登录的本地用户。例如 `sudo arch-chroot "$ROOT" useradd -m -G wheel tester`，再用 `sudo arch-chroot "$ROOT" passwd tester` 设置密码。首次写入启动文件前执行以下命令。

```sh
release=7.2.15-erhai-dev-arch-erhai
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

首次发布时两个 Arch 菜单项都使用 `7.2.15`。卸载镜像后，使用上游稀疏镜像转换器。`MACOS_PROJECT` 为上游检出目录，`DEVICE_SERIAL` 为已经核对的平板 fastboot 序列号。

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

`linux_data` 可留作后续手动配置的 Linux 数据分区。初次重启时按住音量键打开 UniXNU，先验证 Android 和 macOS，再选择 **Arch Linux** 验证基线内核。

## 更新内核与回退

在基线启动成功后，通过 `pacman -U` 安装新版本内核及其对应 headers。使用 `sudo erhai-boot status` 核对 `current` 与 `fallback`。pacman 的安装钩子生成与新内核匹配的 initramfs，校验四个启动文件，并切换 `current`，保留原来的版本用于回退。钩子失败时在当前系统重试 `sudo erhai-boot install RELEASE`。

内核构建应使用独立的 `KERNELRELEASE` 和对应的版本化包名。pacman 会阻止覆盖或删除菜单仍引用的内核包。

若 `7.4.0-rc2` 启动失败，在菜单选择 **Arch Linux (fallback)**。从能启动的 Arch 确认并执行回退。

```sh
sudo erhai-boot rollback 7.4.0-rc2-erhai-dev-arch-erhai 7.2.15-erhai-dev-arch-erhai
sudo erhai-boot status
```

从 Arch 可用 `sudo boot-switch list` 查看菜单，`sudo boot-switch default linux` 持久设置默认项。`sudo boot-switch next macos`、`sudo boot-switch next android` 和 `sudo boot-switch next menu` 设置下次启动并重启。macOS 上使用上游 `boot-switch next linux` 返回 Arch。显式回退项通过 UniXNU 选择。先在真机确认 `/dev/mem` 的邮箱访问和暖重启切换，再启用 `erhai-boot-healthy.service`。

当前固定版本的上游 `tools/install update` 会保留 `unixnu.toml`。在执行增量更新前，用上游预览核对 Stage 0、UEFI 及系统卷的兼容条件。 [上游升级说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/1027e2fe9a0ae000de85d42c9d4f9ab8c57816e8/docs/INSTALL.md#升级)

## 真机验收

记录冷启动三项、Arch 两个内核的 ext4 和设备树加载、滚动更新后的启动、菜单回退及一次性切换。首次桌面检查使用官方 Mesa。填写 [硬件验收矩阵](hardware-matrix.md) 后再将迁移发布到滚动软件源。
