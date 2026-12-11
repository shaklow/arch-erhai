# Arch Erhai

面向一加平板 2 Pro 国行版（`OPD2413`，代号 `erhai`）的 Arch Linux ARM 项目。当前以 UniXNU 为引导，支持 Arch、Android 和 macOS 的三系统方案，实机验收仍在进行。Arch 提供最小根文件系统和可选的 Denial 桌面，使用 Arch Linux ARM 的官方 Mesa。 [UniXNU 测试分支](https://github.com/shaklow/arch-erhai/tree/arch-erhai-unixnu) · [English development notes](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/README.md)

## 安装和验证状态

**UniXNU 测试分支已更新到上游 macOS `v0.7.0`。** UniXNU 内核和启动工具已进入签名 ARM64 软件源。OPD2413 仍需验证三系统启动、Arch 屏幕接管和系统间切换。已安装的 `0.6.x` 可在通过上游兼容校验后增量更新，保留 Arch 菜单和用户数据。从 `0.5.0` 或更早版本迁移需要备份后重新安装和分区。 [UniXNU 安装与回退](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md) · [真机验收清单](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/hardware-matrix.md)

当前 Arch 安装使用 Ubuntu Erhai v1.0.2 固定的共用内核源码，Arch 自己构建 `7.4.0-rc2-erhai-dev-arch-erhai-v102`、匹配的模块和设备树。首次安装时两个 Arch 菜单项都指向这一套内核。UniXNU 从 Arch 的 ext4 根分区读取启动文件。 [内核说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/kernel-7.4-rc2.md)

| 项目 | 入口 |
| --- | --- |
| 内核、headers 和 Arch 启动工具 | [签名 ARM64 软件源](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64) · [Actions 打包记录](https://github.com/shaklow/arch-erhai/actions/runs/48711883911) |
| 最小根文件系统 | [最小 rootfs 构建记录](https://github.com/shaklow/arch-erhai/actions/runs/46400942149) |
| Denial 桌面根文件系统 | [桌面说明与下载](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/desktop.md#verified-arm64-artifacts) |
| 本机固件 | [本地固件包构建说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/package-migration.md) |

## 跟踪上游

GitHub Actions 每天检查 Ubuntu Erhai 的正式发布。发现新版后，流程会配套更新内核提交和固件清单，完成原生 ARM64 构建和 UniXNU 打包验收后，再向测试分支提交 PR。合并由维护者审核。 [上游跟踪工作流](https://github.com/shaklow/arch-erhai/actions/workflows/sync-ubuntu-upstream.yml) · [Ubuntu Erhai 发布](https://github.com/yzddmr6/onepluspad-2pro-mainline/releases)

## 上游项目和历史资料

- 早期 UKI/rEFInd 方案已归档。已有安装可使用归档指南和历史签名包。 [归档源码](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind) · [归档指南](https://github.com/shaklow/arch-erhai/blob/archive-uki-refind/docs/uki.md) · [历史 ARM64 软件包](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)

- 内核和设备适配来自 Ubuntu Erhai 与共用的 `linux-sm8750`。启动链由上游的 Stage 0、板级 UEFI 和 UniXNU 提供。 [共用内核](https://github.com/yzddmr6/linux-sm8750) · [UniXNU 启动集成](https://github.com/yzddmr6/onepluspad-2pro-macos)
- Omarchy 是项目早期的移植参考，原始说明与致谢保留在历史提交中。 [Omarchy 历史说明](https://github.com/shaklow/arch-erhai/blob/fb53c9ddad10fa19ac9fdf0b10ace45e85f357b4/README.md) · [上游致谢](docs/credits.md) · [原项目](https://github.com/TheMojoMan/oneplus-erhai-omarchy)
