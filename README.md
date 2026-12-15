# Arch Erhai

面向一加平板 2 Pro 国行版（OPD2413，代号 `erhai`）的 Arch Linux ARM 项目。使用 UniXNU v0.9.1 引导和 Denial Mobile 的 Perpetua 内核。默认桌面采用 Phonewave 服务、首次登录向导和 `mesa-denial`，也可选最小 Arch 系统。

**仍待实机验证。三种全新安装都会重新分区并清空用户数据。** 请先在其他设备上备份个人文件和原厂镜像。已有系统请先看[更新与恢复](#更新与恢复)。

## 选择安装方式

| 系统 | 默认启动 | 安装指南 |
| --- | --- | --- |
| 仅 Arch | 直接启动 Arch，开机按住音量键可选备用内核或 Fastboot | [单系统](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu-linux.md) |
| Android + Arch | Arch，菜单等待 3 秒 | [双系统](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu-dual.md) |
| Android + Arch + macOS | macOS，菜单等待 3 秒 | [三系统](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md) |

`main` 提供项目导航、上游跟踪和发布工作流。安装脚本、补丁和软件包配方位于 [arch-erhai-unixnu](https://github.com/shaklow/arch-erhai/tree/arch-erhai-unixnu) 分支。请从该分支的仓库根目录开始操作。

```bash
git clone --branch arch-erhai-unixnu --single-branch https://github.com/shaklow/arch-erhai.git
cd arch-erhai
export ARCH_ERHAI="$PWD"
```

- 单系统和双系统只支持从原厂布局全新安装，要求已解锁、C.34、活动槽 A。两者都无需安装 macOS。仅 Arch 模式保留原厂固件分区和 16 GiB 的 `userdata` 占位。
- 三系统需用 [prepare-unixnu.sh](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/scripts/prepare-unixnu.sh) 准备打过补丁的上游安装器。各模式的安装包和工作目录不能混用。
- 新装系统的应用、系统文件和 `/home` 共享一个 ext4 分区 `linux_rootfs`。60 GiB 是[基础镜像](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md#准备-arch-根文件系统)的大小，刷写前会在主机上扩容副本以匹配实际分区。

## 更新与恢复

**Arch** 首次部署后，按[内核更新指南](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md#更新内核与回退)安装 `linux-erhai` 等元包，之后用 `sudo pacman -Syu` 更新。升级后用 `sudo erhai-boot status` 检查启动文件。首次安装的两个内核入口指向同一版本，安装第二个内核后才能回退到旧版本。

**macOS** 单根分区三系统必须使用与目标版本匹配的补丁安装器执行 [增量更新](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md#增量升级-macos-和-unixnu)。当前补丁适配 v0.9.1。先备份并预览 `tools/install update`，确认兼容后再执行。原有 `linux_rootfs` 和 `linux_data` 分区不会自动合并。

**恢复** 保留安装器生成的私人安装包、备份和完整工作目录。试启动失败时不要提交常驻引导。按对应安装指南恢复，原厂分区表和启动镜像备份无法恢复个人文件。旧 SDDM 或 UKI/rEFInd 安装请先备份，切换方案需按目标模式重新部署。

## 构建与验证

`7.3.7-perpetua-erhai-3` 已通过 [ARM64 原生编译](https://github.com/shaklow/arch-erhai/actions/runs/49453958054/job/152234136465) 和 [UniXNU 打包检查](https://github.com/shaklow/arch-erhai/actions/runs/49453958054/job/152243617104)。[离线测试](https://github.com/shaklow/arch-erhai/actions/runs/49192437324) 覆盖单、双系统模拟引导、三系统安装器的更新与恢复流程、分区规划及 ext4 扩容。平板上的启动、硬件功能和数据保留仍需按[实机验收清单](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/hardware-matrix.md)验证。

| 项目 | 获取与说明 |
| --- | --- |
| 内核、头文件、启动工具和国行适配包 | [签名 ARM64 软件源](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64) · [内核适配说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/perpetua.md) |
| 可选 Iris 视频加速 | [VA-API 驱动、GStreamer 播放与硬编码检查](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/video.md#optional-iris-va-support) |
| Phonewave 桌面根文件系统 | [构建记录与下载](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/desktop.md#verified-arm64-artifacts) |
| 最小根文件系统 | [构建说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/README.md#build-the-minimal-root-filesystem) |
| OPD2413 本地固件 | [从 Ubuntu Erhai v1.0.2 构建私有包](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/package-migration.md#current-phonewave-packages) |

根文件系统归档还需配套内核、启动工具和本地固件，不能直接刷入设备。请勿公开设备备份、校准数据和私有固件。

## 跟踪上游

[每日检查](https://github.com/shaklow/arch-erhai/actions/workflows/sync-ubuntu-upstream.yml)分别跟踪 Denial 的内核分支和 Ubuntu Erhai 固件发布。候选更新通过 ARM64 编译和 UniXNU 打包检查后提交 PR，等待审核。UniXNU 版本升级时还需单独核对安装器补丁。详见[开发说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/README.md)和[维护指南](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/AGENTS.md)。

## 上游项目和历史资料

- 早期 UKI/rEFInd 方案已归档。已有安装可使用归档指南和历史签名包。 [归档源码](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind) · [归档指南](https://github.com/shaklow/arch-erhai/blob/archive-uki-refind/docs/uki.md) · [历史 ARM64 软件包](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)
- [Denial Mobile](https://github.com/denialwm/linux-perpetua) 提供内核和移动设备适配。[Ubuntu Erhai](https://github.com/yzddmr6/onepluspad-2pro-mainline) 提供国行固件清单和部分设备修复。引导继续使用 [Stage 0 和 UniXNU](https://github.com/yzddmr6/onepluspad-2pro-macos)。
- Omarchy 是项目早期的移植参考，原始说明与致谢保留在历史提交中。 [Omarchy 历史说明](https://github.com/shaklow/arch-erhai/blob/fb53c9ddad10fa19ac9fdf0b10ace45e85f357b4/README.md) · [上游致谢](docs/credits.md) · [原项目](https://github.com/TheMojoMan/oneplus-erhai-omarchy)
