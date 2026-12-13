# Arch Erhai

面向一加平板 2 Pro 国行版（`OPD2413`，代号 `erhai`）的 Arch Linux ARM 项目。当前以 UniXNU 为引导，支持 Arch、Android 和 macOS 的三系统方案，实机验收仍在进行。默认桌面使用 Denial Mobile 官方软件源、Phonewave 服务及其 Mesa。保留最小 Arch 镜像。旧 SDDM 系统请备份后全新安装。 [UniXNU 测试分支](https://github.com/shaklow/arch-erhai/tree/arch-erhai-unixnu) · [English development notes](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/README.md)

## 安装和验证状态

**UniXNU 测试分支已更新到上游 macOS `v0.7.0`。** UniXNU 内核和启动工具已进入签名 ARM64 软件源。OPD2413 仍需验证三系统启动、Arch 屏幕接管和系统间切换。已安装的 `0.6.x` 可在通过上游兼容校验后增量更新，保留 Arch 菜单和用户数据。从 `0.5.0` 或更早版本迁移需要备份后重新安装和分区。 [UniXNU 安装与回退](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/unixnu.md) · [真机验收清单](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/hardware-matrix.md)

Arch 内核源码已迁移到 Denial Mobile 的 `linux-perpetua`，首个候选版本为 `7.3.7-perpetua-erhai-1`。已通过配置、设备树和主机测试，完整编译、UniXNU 打包和实机验收待进行。下表的签名包和构建记录仍可能对应旧版。升级时请保留可用的回退入口。 [迁移说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/perpetua.md)

| 项目 | 入口 |
| --- | --- |
| 内核、headers 和 Arch 启动工具 | [签名 ARM64 软件源](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64) · [Actions 打包记录](https://github.com/shaklow/arch-erhai/actions/runs/48711883911) |
| 最小根文件系统 | [最小 rootfs 构建记录](https://github.com/shaklow/arch-erhai/actions/runs/46400942149) |
| Denial 桌面根文件系统 | [桌面说明与下载](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/desktop.md#verified-arm64-artifacts) |
| 本机固件 | [本地固件包构建说明](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/package-migration.md) |

## 跟踪上游

桌面和设备服务通过官方签名源随 `pacman -Syu` 更新。国行适配集中在 `erhai-overrides`。GitHub Actions 每天分别检查 Denial 的内核分支和 Ubuntu Erhai 的固件发布。候选更新通过 ARM64 编译和 UniXNU 打包检查后提交 PR，等待审核。 [跟踪工作流](https://github.com/shaklow/arch-erhai/actions/workflows/sync-ubuntu-upstream.yml)

## 上游项目和历史资料

- 早期 UKI/rEFInd 方案已归档。已有安装可使用归档指南和历史签名包。 [归档源码](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind) · [归档指南](https://github.com/shaklow/arch-erhai/blob/archive-uki-refind/docs/uki.md) · [历史 ARM64 软件包](https://github.com/shaklow/my-arch-repo/releases/tag/packages-aarch64)

- [Denial Mobile](https://github.com/denialwm/linux-perpetua) 提供内核和移动设备适配。[Ubuntu Erhai](https://github.com/yzddmr6/onepluspad-2pro-mainline) 提供国行固件清单和部分设备修复。引导继续使用 [Stage 0 和 UniXNU](https://github.com/yzddmr6/onepluspad-2pro-macos)。
- Omarchy 是项目早期的移植参考，原始说明与致谢保留在历史提交中。 [Omarchy 历史说明](https://github.com/shaklow/arch-erhai/blob/fb53c9ddad10fa19ac9fdf0b10ace45e85f357b4/README.md) · [上游致谢](docs/credits.md) · [原项目](https://github.com/TheMojoMan/oneplus-erhai-omarchy)
