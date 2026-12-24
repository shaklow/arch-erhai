# OPD2413 的 Android + Arch 双系统

源码构建默认使用 [Omokage 主题和预览](../firmware/omokage/README.md)。请在构建主机安装 Pillow（Arch 的 `python-pillow`，Debian 的 `python3-pil`）。如需原版卡片菜单，构建前执行 `export ERHAI_PICKER=stock`。主题编译进 UniXNU，预构建 EFI 不会换肤。已安装设备不要为换肤重新分区。

这是实验性全新安装路径，尚未实机验证。它复用 [上游 v0.15.0](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/v0.15.0) 的 Stage 0、UniXNU 图形菜单、Ext4Dxe 和 RAM 安装环境。不需要 macOS 系统盘、Apple SDK、IPSW 或 BOOT.BIN。只保留 Arch 引导时请使用[单系统流程](unixnu-linux.md)。需要 macOS 时请改用[三系统流程](unixnu.md)。

**试启动阶段会重新分区并清空 Android 用户数据。** 先独立备份个人文件、恢复所需的原厂固件和解锁信息。工具备份 GPT 与三个启动分区，无法恢复用户数据。只支持已解锁、原厂 GPT 和原厂启动镜像、活动槽 A、C.34 的 OPD2413。已有双系统或三系统会被拒绝。不要直接删除三系统的 macOS 分区。不要在改动引导后接受 Android OTA 或回锁。

## 布局

保留前 14 个分区以及 userdata 的起点、类型、GUID 和属性。首次安装指定 Android 容量，至少 16 GiB。以下表格列出 userdata 之后的分区。

| 名称 | 大小 | 用途 |
|---|---:|---|
| macos_esp | 1 GiB | 上游 UEFI 按此名称寻找 FAT32 启动分区，只放 UniXNU、Ext4Dxe 和双系统菜单 |
| macos_nvram | 8 MiB | 保留上游分区名与类型，初始化为空 |
| linux_rootfs | 剩余全部，至少 68 GiB | Arch、内核、应用和 /home 共享 ext4 |

菜单默认为 Arch，保留 Arch 备用内核、Android、重启、关机和 Fastboot。Android 入口沿用上游的一次性重启机制。没有 macOS 菜单项或 APFS 分区。

## 1. 生成专用引导包

先按[全新安装前检查](unixnu.md#全新安装前检查)准备 libext2fs 开发文件和 C 编译器，确认 Android 快照状态为 `none`。

使用 x86_64 Linux、Python 3.12+、Docker、Git、make、Clang、LLD、LLVM、mtools、e2fsprogs 和 fastboot。按照[上游主机准备说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.15.0/docs/INSTALL.md)设置 USB 权限和 udev 规则。使用干净的上游检出目录。输入、输出、备份均放在两个仓库之外。不要公开个人安装包和备份。

在 arch-erhai 仓库根目录打开 Bash。下面的命令使用同一个终端及工作目录。先替换序列号并确认 fastboot 只列出目标设备。

```bash
ARCH_ERHAI=$PWD
PRIVATE="$HOME/erhai-dual-private"
UP="$PRIVATE/upstream"
WORK="$PRIVATE/work"
DEVICE_SERIAL=REPLACE_WITH_DEVICE_SERIAL
umask 077
mkdir -p "$PRIVATE/inputs"
git clone --depth=1 --branch v0.15.0 https://github.com/yzddmr6/onepluspad-2pro-macos.git "$UP"
test "$(git -C "$UP" rev-parse HEAD)" = c5dee36fa8637bc6b558168fc0609f5ae8750547 || exit 1
dual=(python3 "$ARCH_ERHAI/installer/unixnu_dual.py" --upstream "$UP" --bundle "$PRIVATE/bundle")
device=(--serial "$DEVICE_SERIAL" --work "$WORK")
cd "$PRIVATE"
fastboot devices
python3 -B "$UP/tools/installer-build" --inputs "$PRIVATE/inputs" --output "$PRIVATE/ram"
python3 -B "$UP/tools/install" inspect --serial "$DEVICE_SERIAL" \
  --installer-image "$PRIVATE/ram/installer.img"
"${dual[@]}" build --inputs "$PRIVATE/inputs" --installer "$PRIVATE/ram/installer.img"
```

`inspect` 通过 fastboot 临时启动 RAM 环境，校验本机设备树后返回引导加载器。v0.14.0 起在启动时生成内存表，12 GB 和 16 GB 机型构建时不再需要导出映射。双系统使用独立的构建入口，不能把生成的包交给上游 macOS 安装器。

## 2. 只读准备与备份

下面的示例为 Android 分配 96 GiB。此步临时启动 RAM 环境，只在主机写文件。核对输出的容量、分区表和设备身份。完整保留 `work` 和 `bundle`，尤其是 `work/backup`。

```bash
"${dual[@]}" prepare "${device[@]}" --android-gib 96
PARTUUID=$(python3 -c 'import json,sys; print(next(p["guid"] for p in json.load(open(sys.argv[1]))["table"]["parts"] if p["name"]=="linux_rootfs").lower())' "$WORK/dual.json")
echo "$PARTUUID"
```

在 ARM64 Arch 主机上设置本机的 `ARCH_ERHAI` 和上面打印的 `PARTUUID`。按[准备 Arch 根文件系统](unixnu.md#准备-arch-根文件系统)创建 60 GiB ext4 镜像，安装 `erhai-boot 0.2.0-2`、`erhai-boot-switch 0.14.0-1` 或后续兼容版本、Perpetua 实体包和`erhai-firmware`。**只执行到卸载镜像并完成 e2fsck 为止**，跳过三系统的分区、稀疏转换和刷写命令。将未挂载的原始 ext4 文件传回主机的 `$PRIVATE/arch-linux_rootfs.ext4`。

以下操作回到原来的 Linux 安装主机，沿用第一节定义的 Bash 变量。60 GiB 只是基础镜像尺寸。trial 会先用 GNU coreutils 和 resize2fs 在工作目录扩容镜像副本，检查 ext4 后再生成稀疏镜像，原文件保留。工作目录需支持稀疏文件和硬链接，并预留副本及输出空间。请使用本版 prepare 创建的新计划，旧版分区计划仅用于恢复原厂。不要使用三系统的补丁目录。

## 3. 破坏性安装和临时启动

**执行前再次确认备份。** 此步会将 RAM 安装器暂存到 boot_a，改写 GPT，擦除 userdata、metadata 和 linux_rootfs，写入两个启动相关分区及 Arch。临时启动组合镜像前会设置一次性检测标记。镜像转换和刷写期间保持供电，不要拔线。

```bash
"${dual[@]}" trial "${device[@]}" --rootfs "$PRIVATE/arch-linux_rootfs.ext4" --erase-android
```

试启动使用[稀疏分片](unixnu.md#分片刷写与续刷)，需要完整覆盖时在上述 trial 命令加 `--full-overwrite`。只有在 linux_rootfs 写入中断且 `$WORK/linux-root.parts/progress.json` 已生成时，才可用下面的命令恢复。保持原设备、bundle、工作目录和分区内容不变，回到 bootloader fastboot。此处保留 trial 的显式确认参数。续刷会核对已修改的 GPT 和暂存的 boot_a，不会再分区、擦除或重写 ESP。若在更早阶段中断或已试启动成功，请勿使用此命令。

```bash
"${dual[@]}" trial "${device[@]}" --resume --erase-android
```


确认图形菜单没有 macOS，进入 Arch。核对根分区 PARTUUID、显示、键盘和触控。只有成功进入本机 Arch，且 `boot-switch list` 正确显示 Android 与 Linux，才在平板上执行以下操作。

```bash
findmnt -no PARTUUID /
sudo boot-switch list
sudo boot-switch clear-attempts
sudo boot-switch dump
```

确认启动保护计数为零（`guard=launcher:0 boot_bin:0 macos:0 linux:0`，slot 和 sequence 可非零）后，保持供电，重启时使用硬件按键进入 bootloader fastboot。若进入暂存的 RAM 安装器，等它超时返回 fastboot。不要在 RAM 环境手动清除标记来跳过验证。

## 4. 确认常驻引导或恢复

仅在上述试启动成功且平板回到 bootloader fastboot 后，在主机运行以下命令。工具核对试启动记录、计划、设备、启动分区和 SDAM2 标记，再写入常驻 boot_a 并读回校验。完成后停在 fastboot，由用户决定何时重启。

```bash
"${dual[@]}" commit "${device[@]}" --arch-booted
```

`erhai-boot-switch >= 0.15.0-2` 默认启用通用的 `erhai-boot-healthy.service`（不依赖 `display-manager.service`，在 `sshd.service` 等通用登录/桌面服务稳定运行 15 秒后自动清除尝试计数）；若实机验证阶段需要手动排查或禁用了该服务，可在确认登录正常后运行 `sudo boot-switch clear-attempts`。分别验证冷启动、Android、Arch 和 `sudo boot-switch next android`。使用[多内核管理](kernel-series.md)设置默认系列。单内核时高级选项隐藏。切换默认项使用 `sudo boot-switch default android` 或 `sudo boot-switch default linux`。不要使用上游 macOS 的 update 命令维护双系统。

若试启动失败，停止操作，不要执行 commit。仅当可以进入 bootloader fastboot、原备份仍完整、GPT 与原始表或计划表完全一致时，才可以选择以下**清空数据的恢复流程**。它会恢复原厂 GPT 和启动分区，清除 Android 用户数据，丢失 Arch 分区的访问入口。中断造成 GPT 不匹配时工具会拒绝写入，应保留所有文件并单独评估恢复。

```bash
"${dual[@]}" restore "${device[@]}" --erase-android
```
