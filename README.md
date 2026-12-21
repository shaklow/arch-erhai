# Arch Erhai

面向一加平板 2 Pro 国行版（OPD2413，代号 `erhai`）的 Arch Linux ARM 项目。使用 UniXNU v0.14.0 引导和 Denial Mobile 的 Perpetua 内核。默认桌面采用 Phonewave 服务、首次登录向导和 [Arch Linux ARM 官方 Mesa](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/desktop.md#erhai-graphics)（通过 `phonewave-image-erhai` 跟踪上游依赖），也可选最小 Arch 系统。

**仍待实机验证。四种全新安装都会重新分区并清空用户数据。** 请先在其他设备上备份个人文件和原厂镜像。已有系统请先看[更新与恢复](#更新与恢复)。

## 选择安装方式

| 系统 | 默认启动 | 安装指南 |
| --- | --- | --- |
| 仅 Arch | 直接启动 Arch，开机按住音量键可选备用内核或 Fastboot | [单系统](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu-linux.md) |
| Android + Arch | Arch，菜单等待 3 秒 | [双系统](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu-dual.md) |
| Arch + macOS | macOS，菜单等待 3 秒，不启动 Android | [双系统](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md#选择安装布局) |
| Android + Arch + macOS | macOS，菜单等待 3 秒 | [三系统](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md) |

`main` 提供项目导航、上游跟踪和发布工作流。安装脚本、补丁和软件包配方位于 [arch-erhai-unixnu](https://github.com/shaklow/arch-erhai/tree/arch-erhai-unixnu) 分支。请从该分支的仓库根目录开始操作。

```bash
git clone --branch arch-erhai-unixnu --single-branch https://github.com/shaklow/arch-erhai.git
cd arch-erhai
export ARCH_ERHAI="$PWD"
```

- 仅 Arch 和 Android + Arch 只支持从原厂布局全新安装，要求已解锁、C.34、活动槽 A。两者都无需安装 macOS。仅 Arch 模式保留原厂固件分区和 16 GiB 的 `userdata` 占位。
- Arch + macOS 和三系统可使用[平板端自动安装](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md#平板端自动安装)，全新安装会清空设备数据。电脑端构建请用 [prepare-unixnu.sh](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/scripts/prepare-unixnu.sh) 准备打过补丁的上游安装器。各模式的安装包和工作目录不能混用。
- 新装系统的应用、系统文件和 `/home` 共享一个 ext4 分区 `linux_rootfs`。60 GiB 是[基础镜像](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md#准备-arch-根文件系统)的大小，刷写前会在主机上扩容副本以匹配实际分区。

## UniXNU 启动主题

从源码构建时默认使用 [Omokage](https://github.com/shaklow/arch-erhai/tree/arch-erhai-unixnu/firmware/omokage)，保留触摸、按键、语言切换和高级内核菜单。构建主机需安装 Pillow。要保留原版卡片，构建前设置 `export ERHAI_PICKER=stock`。上游预构建 EFI 不含此主题。已安装设备请按[兼容更新说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md#系统盘兼容时的增量更新)检查布局和版本，不要为换肤重新分区。

![UniXNU Omokage 菜单模拟预览](https://raw.githubusercontent.com/shaklow/arch-erhai/arch-erhai-unixnu/firmware/omokage/preview.png)

[中文菜单预览](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/firmware/omokage/chinese.png)中，英文菜单沿用 Dersu Uzala 笔刷体，汉字使用 Aa 玫瑰庄园体，内核版本号保留常规字体。中文字体仅供非商业使用，仓库只收录菜单所需的 83 个汉字位图。

主题来自 [CECHAMO81](https://github.com/CECHAMO81/Omokage_Grub_Theme)，插画作者为 [Rella](https://www.pixiv.net/en/users/163536)。初音未来 © Crypton Future Media, INC.，美术素材遵循原作署名和非商业使用条件。

## 更新与恢复

**Arch** 默认使用 `linux-erhai`，集成 Ubuntu 快充和 Denial PLC，适用于 C.34 QBG。升级前请核对[电量计类型](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/erhai-variants.md)。通过[多内核管理指南](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/kernel-series.md)从同一正式源可选装 `linux-erhai-lts`（Denial 充电，项目备用系列，与主力版共享 Perpetua 基线），然后在 Arch Advanced 中临时选择启动内核。每个系列独立随 `sudo pacman -Syu` 更新，同系列仅保留当前版本。只有一个系列时，请提前准备外部恢复备份。旧版用户首次切换前请按指南备份并升级菜单固件。

**macOS** 已适配 UniXNU v0.14.0。从 v0.13.x 升级请先备份，再按[电脑端保留数据更新指南](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md#增量升级-macos-和-unixnu)预览同布局更新。平板端“重装 macOS”会清空 macOS 数据。新版启动计数需要 `erhai-boot-switch >= 0.14.0`。[定制平板镜像](https://github.com/shaklow/arch-erhai/releases/tag/tablet-v0.14.0-1)为实验版，尚未实机验证。

**恢复** 保留安装器生成的私人安装包、备份和完整工作目录。试启动失败时不要提交常驻引导。按对应安装指南恢复，原厂分区表和启动镜像备份无法恢复个人文件。旧 SDDM 或 UKI/rEFInd 安装请先备份，切换方案需按目标模式重新部署。

## 构建与验证

[ARM64 构建和打包](https://github.com/shaklow/arch-erhai/actions/workflows/build-kernel.yml)分别编译两个系列，检查内核和头文件配对、菜单生成及卸载保护。主源提供默认内核和引导工具，可选测试源提供 Testing 内核和头文件。LTS 暂未提供。

| 项目 | 获取与说明 |
| --- | --- |
| 内核、头文件、启动工具和国行适配包 | [签名 ARM64 软件源](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64) · [内核适配说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/perpetua.md) |
| 可选 Iris 视频加速 | [VA-API 驱动、GStreamer 播放与硬编码检查](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/video.md#optional-iris-va-support) |
| Phonewave 桌面根文件系统 | [构建记录与下载](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/desktop.md#verified-arm64-artifacts) |
| 最小根文件系统 | [构建说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/README.md#build-the-minimal-root-filesystem) |
| OPD2413 设备固件 | [安装 Denial 版 erhai-firmware](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/package-migration.md#current-phonewave-packages) |

根文件系统归档还需配套内核、启动工具和本地固件，不能直接刷入设备。请勿公开设备备份、校准数据和私有固件。

## 跟踪上游

[每日检查](https://github.com/shaklow/arch-erhai/actions/workflows/sync-ubuntu-upstream.yml)跟踪 Denial 的内核分支。候选更新通过 ARM64 编译和 UniXNU 打包检查后提交 PR，等待审核。UniXNU 版本升级时还需单独核对安装器补丁。详见[开发说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/README.md)和[维护指南](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/AGENTS.md)。

## 上游项目和历史资料

- [原单内核回退方案](https://github.com/shaklow/arch-erhai/tree/archive/unixnu-single-kernel)保留迁移前的安装器、脚本和文档。
- [独立 Mu-Silicium 和 rEFInd 实验](https://github.com/shaklow/arch-erhai/tree/experiment/refind-mu/experimental/refind-mu)单独维护，不参与 UniXNU 正式发布。

- 早期 UKI/rEFInd 方案已归档。已有安装可使用归档指南和历史签名包。 [归档源码](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind) · [归档指南](https://github.com/shaklow/arch-erhai/blob/archive-uki-refind/docs/uki.md) · [历史 ARM64 软件包](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)
- [Denial Mobile](https://github.com/denialwm/linux-perpetua) 提供内核、Erhai 设备固件和移动设备适配。[Ubuntu Erhai](https://github.com/yzddmr6/onepluspad-2pro-mainline) 提供充电适配和部分设备修复。引导继续使用 [Stage 0 和 UniXNU](https://github.com/yzddmr6/onepluspad-2pro-macos)。
- Omarchy 是项目早期的移植参考，原始说明与致谢保留在历史提交中。 [Omarchy 历史说明](https://github.com/shaklow/arch-erhai/blob/fb53c9ddad10fa19ac9fdf0b10ace45e85f357b4/README.md) · [上游致谢](docs/credits.md) · [原项目](https://github.com/TheMojoMan/oneplus-erhai-omarchy)
