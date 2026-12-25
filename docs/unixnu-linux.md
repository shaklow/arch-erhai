# OPD2413 仅启动 Arch Linux

源码构建默认使用 [Omokage 主题和预览](../firmware/omokage/README.md)。请在构建主机安装 Pillow（Arch 的 `python-pillow`，Debian 的 `python3-pil`）。如需原版卡片菜单，构建前执行 `export ERHAI_PICKER=stock`。主题编译进 UniXNU，预构建 EFI 不会换肤。已安装设备不要为换肤重新分区。

**实验性全新安装，尚未实机验证。试启动会重分区并清空 Android 用户数据。** 仅用于已解锁、C.34、原厂 GPT 和启动镜像、活动槽 A 的 256 GB 或 512 GB OPD2413。请先独立备份个人资料和原厂固件。已有双系统或三系统不能就地转换。请勿回锁或使用 Android OTA。

UniXNU v0.16.0 的独立 Stage 0 不嵌入 Android 内核。默认零等待直启 Arch，开机按住音量键可进入菜单，选择备用内核、重启、关机或 Fastboot。没有 Android 和 macOS 入口。要继续使用 Android，请按[双系统说明](unixnu-dual.md)安装。

保留前 14 个原厂分区（包括 super）及其他固件，userdata 按上游最小值保留 16 GiB。保留 UniXNU 使用的 macos_esp（1 GiB）和空的 macos_nvram（8 MiB），无需安装 macOS。剩余空间全部划给 linux_rootfs（至少 68 GiB），系统、应用和 /home 共享 ext4。软件源更新不会改变现有系统的引导模式。

## 1. 生成私人引导包

先按[全新安装前检查](unixnu.md#全新安装前检查)准备 libext2fs 开发文件和 C 编译器，确认 Android 快照状态为 `none`。

使用 x86_64 Linux、Python 3.12+、Docker、Git、make、Clang、LLD、LLVM、mtools、e2fsprogs 和 fastboot。按照[上游主机准备说明](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/v0.16.0/docs/INSTALL.md)设置 USB 权限和 udev 规则。使用干净的上游检出目录。输入、输出、备份均放在两个仓库之外。不要公开个人安装包和备份。

在 arch-erhai 仓库根目录打开 Bash。下面的命令使用同一个终端及工作目录。先替换序列号并确认 fastboot 只列出目标设备。

```bash
ARCH_ERHAI=$PWD
PRIVATE="$HOME/erhai-linux-private"
UP="$PRIVATE/upstream"
WORK="$PRIVATE/work"
DEVICE_SERIAL=REPLACE_WITH_DEVICE_SERIAL
umask 077
mkdir -p "$PRIVATE/inputs"
git clone --depth=1 --branch v0.16.0 https://github.com/yzddmr6/onepluspad-2pro-macos.git "$UP"
test "$(git -C "$UP" rev-parse HEAD)" = 99d7077fe9ae0889d7c428395dc91a27b5b6fb83 || exit 1
arch=(python3 "$ARCH_ERHAI/installer/unixnu_dual.py" --layout linux --upstream "$UP" --bundle "$PRIVATE/bundle")
device=(--serial "$DEVICE_SERIAL" --work "$WORK")
cd "$PRIVATE"
fastboot devices
python3 -B "$UP/tools/installer-build" --inputs "$PRIVATE/inputs" --output "$PRIVATE/ram"
python3 -B "$UP/tools/install" inspect --serial "$DEVICE_SERIAL" \
  --installer-image "$PRIVATE/ram/installer.img"
"${arch[@]}" build --inputs "$PRIVATE/inputs" --installer "$PRIVATE/ram/installer.img"
```

`inspect` 通过 fastboot 临时启动 RAM 环境，校验本机设备树后返回引导加载器。v0.14.0 起在启动时生成内存表，12 GB 和 16 GB 机型构建时不再需要导出映射。纯 Linux 使用独立的构建入口，不能把生成的包交给上游 macOS 安装器。

## 2. 只读准备与备份

所有子命令都通过上面的 Bash 数组传入全局参数 `--layout linux`。不传 `--android-gib`。准备阶段临时启动 RAM 环境，备份原始 GPT 和三个 Android 启动分区到主机。从密封的 RAM 安装镜像提取 ABL 启动设备树，Arch 则从 ext4 加载和内核配套的设备树。请核对序列号、容量和分区表，另存整个 bundle 和 work 目录。沿用共享安装器的计划文件名 dual.json。

```bash
"${arch[@]}" prepare "${device[@]}"
PARTUUID=$(python3 -c 'import json,sys; print(next(p["guid"] for p in json.load(open(sys.argv[1]))["table"]["parts"] if p["name"]=="linux_rootfs").lower())' "$WORK/dual.json")
echo "$PARTUUID"
```

在 ARM64 Arch 主机上设置本机的 `ARCH_ERHAI` 和上面打印的 `PARTUUID`。按[准备 Arch 根文件系统](unixnu.md#准备-arch-根文件系统)创建 60 GiB ext4 镜像，安装 `erhai-boot 0.2.0-2`、`erhai-boot-switch 0.14.0-1` 或后续兼容版本、Perpetua 实体包和`erhai-firmware`。**只执行到卸载镜像并完成 e2fsck 为止**，跳过三系统的分区、稀疏转换和刷写命令。将未挂载的原始 ext4 文件传回主机的 `$PRIVATE/arch-linux_rootfs.ext4`。

以下操作回到原来的 Linux 安装主机，沿用第一节定义的 Bash 变量。60 GiB 只是基础镜像尺寸。trial 会先用 GNU coreutils 和 resize2fs 在工作目录扩容镜像副本，检查 ext4 后再生成稀疏镜像，原文件保留。工作目录需支持稀疏文件和硬链接，并预留副本及输出空间。请使用本版 prepare 创建的新计划，旧版分区计划仅用于恢复原厂。不要使用三系统的补丁目录。

## 3. 破坏性安装与试启动

**从这里开始会丢失数据。** 确认备份完整并保持供电。安装器暂存 RAM 安装器到 boot_a，改写 GPT，擦除 userdata、metadata 和 linux_rootfs，刷入 ESP、空 NVRAM 和 Arch 根分区，最后临时启动独立镜像。

```bash
"${arch[@]}" trial "${device[@]}" --rootfs "$PRIVATE/arch-linux_rootfs.ext4" --erase-android
```

试启动使用[稀疏分片](unixnu.md#分片刷写与续刷)，需要完整覆盖时在上述 trial 命令加 `--full-overwrite`。只有在 linux_rootfs 写入中断且 `$WORK/linux-root.parts/progress.json` 已生成时，才可用下面的命令恢复。保持原设备、bundle、工作目录和分区内容不变，回到 bootloader fastboot。此处保留 trial 的显式确认参数。续刷会核对已修改的 GPT 和暂存的 boot_a，不会再分区、擦除或重写 ESP。若在更早阶段中断或已试启动成功，请勿使用此命令。

```bash
"${arch[@]}" trial "${device[@]}" --resume --erase-android
```


在平板上登录 Arch，检查显示、输入和根分区。执行以下命令核对 PARTUUID 与准备阶段的值相符，系统列表只包含 linux。

```bash
findmnt -no PARTUUID /
sudo boot-switch list
```

仅在上述检查通过后，在本机 Arch 清除试启动标记并确认`guard=` 中 launcher、boot_bin、macos、linux 四项均为零。不要在 RAM 安装器中清除标记。

```bash
sudo boot-switch clear-attempts
sudo boot-switch dump
```

## 4. 确认或恢复

成功后用硬件按键回到 bootloader fastboot。若进入暂存的 RAM 安装器，等它超时返回 fastboot。主机执行以下命令会再次核对设备、分区、试启动记录和 SDAM2 标记，再写入并读回校验 boot_a，结束时停在 fastboot。

```bash
"${arch[@]}" commit "${device[@]}" --arch-booted
```

验证冷启动、热重启及音量键菜单。使用[多内核管理](kernel-series.md)设置默认系列。单内核时高级选项隐藏。Phonewave 测试期间每次登录成功后手动执行 `sudo boot-switch clear-attempts`。不要使用上游 macOS 更新工具。

**试启动失败时禁止执行 commit。** 如果仍可进入 bootloader fastboot、原备份完整且 GPT 精确匹配原始表或计划表，可选择以下破坏性恢复。它还原原厂分区表和启动分区，清除 Android 用户数据并移除 Arch 分区入口，无法找回个人文件。分区表不匹配时应停止并保留所有备份。

```bash
"${arch[@]}" restore "${device[@]}" --erase-android
```
