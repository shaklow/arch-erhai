# UniXNU 多内核管理

`arch-erhai-unixnu` 统一维护两个系列。Arch Advanced 子菜单需要带补丁的固件。含 macOS 的布局也可使用[预构建模式](unixnu.md#可选的免编译模式)的固定双入口，请先查看上游清单兼容性。日常内核升级不改 ESP。旧方案保存在 [archive/unixnu-single-kernel](https://github.com/shaklow/arch-erhai/tree/archive/unixnu-single-kernel)。

| 系列 | 文件和模块 | 使用场景 |
| --- | --- | --- |
| `linux-erhai` | `7.3.7-perpetua-erhai-5` | 默认安装，使用 Denial 充电驱动 |
| `linux-erhai-testing` | `7.3.7-perpetua-erhai-testing-2` | 可选，使用 Ubuntu 快充和 Denial PLC。先核对 [C.34 QBG 条件](charging.md) |
| `linux-erhai-lts` | 待选择并验证基线 | 只预留菜单、安装标记和管理支持，尚未提供软件包 |

## 菜单和默认项

平板开机时按住音量键打开菜单。选择 **Arch Linux** 启动默认内核。安装多个系列后，选择 **Arch Advanced** 查看各内核，星号标明默认项。选中卡片时状态栏显示完整版本。选择另一个系列只影响这次启动。选择 **Back** 或等待超时可返回主菜单。Android 与 macOS 仍由原来的选择器管理。

`boot-switch default linux` 设置默认操作系统。`erhai-boot set-default` 只更改 Arch 内部的默认内核。例子假定两个系列都已经安装。

```bash
sudo erhai-boot list
sudo erhai-boot set-default linux-erhai
sudo erhai-boot status
sudo erhai-boot verify
```

## 安装与更新

使用同一次通过检查的 ARM64 构建产物。首次部署遵循[根文件系统说明](unixnu.md#准备-arch-根文件系统)，只安装主力内核、引导工具和`erhai-firmware`。头文件按需安装。保留外部恢复备份，尤其是只有一个内核时。

仅在需要备用测试内核时启用 `[myarchrepo-erhai-testing]`。这个源也包含实验性 Mesa。只使用测试内核时，将下面的条目放在现有源之后，保持原有图形驱动的优先级。已配置此源的用户不要重复添加。沿用主源公钥，保持签名验证。

```ini
[myarchrepo-erhai-testing]
SigLevel = Required TrustedOnly
Server = https://repo.erenche.one/testing/$arch
Server = https://github.com/shaklow/my-arch-repo/releases/download/packages-erhai-testing-$arch
```

```bash
sudo pacman -Syu --needed linux-erhai-testing
sudo erhai-boot list
sudo erhai-boot verify
```

编译外部模块时一并安装 `linux-erhai-testing-headers`。测试内核使用实验充电驱动，尚未实机验证。安装后保留测试源以便更新。

常规更新使用 `sudo pacman -Syu`。同名包替换旧文件，pacman 钩子会重新生成每个系列的 initramfs 并更新列表。手动修改启动参数或 initramfs 配置后运行 `sudo erhai-boot refresh`。不要在新内核启动前卸载仍在运行或设为默认的系列。先切换默认项、启动目标系列并核对 `uname -r`。卸载测试版时，如果还安装了对应头文件，需一并删除。

```bash
sudo pacman -R linux-erhai-testing
sudo erhai-boot verify
```

## 升级失败与恢复

`/usr/lib/erhai/series/<包名>` 记录每个包的内核版本。工具检查模块摘要、镜像、DTB、启动参数及 initramfs 中的模块目录，在 ext4 上生成新目录。只有文件全部通过验证后才切换 `/boot/erhai` 指针。`current` 和 `fallback` 使用硬链接，分别对应默认系列和另一已安装系列。只有一个系列时两者相同。菜单读取 `/boot/erhai/kernels.toml`，索引缺失或格式异常时保留固定入口。

pacman 提交和引导文件切换是两个步骤。钩子失败时旧启动文件可能已没有匹配模块。保持开机，检查磁盘空间、`erhai-firmware`与软件包，必要时重装出错的系列，然后执行下列检查。验证失败时不要重启。

```bash
sudo erhai-boot repair
sudo erhai-boot verify
```

从旧 UniXNU 版本迁移时，先备份根分区和启动分区，在测试副本中安装配套引导、固定名内核和头文件，核对新菜单和模块。首次成功进入新系列后可用 `sudo bash scripts/retire-legacy-kernels.sh` 预览遗留的版本化 Perpetua 包。加 `--remove` 时脚本会再次验证启动文件及运行内核，并由 pacman 确认卸载。这一步只涉及历史命名方案。软件包缓存仍由 pacman 的缓存策略管理。

## 开发分支验证记录

- [v0.11.1 安装器回归](https://github.com/shaklow/arch-erhai/actions/runs/49713528511)覆盖离线引导、安装、增量更新、恢复及 ext4 扩容。
- [两套 ARM64 内核](https://github.com/shaklow/arch-erhai/actions/runs/49714030751)都完成了外部模块编译。[打包流程](https://github.com/shaklow/arch-erhai/actions/runs/49716752744)验证了 pacman 双系列共存、切换默认、移除保护及卸载测试系列。测试根目录使用预生成的 initramfs，实机固件和真实 ext4 挂载上的升级钩子仍需验证。
- [六个开发包](https://github.com/shaklow/arch-erhai/actions/runs/49716752744/artifacts/16962417294)的 ZIP 摘要为 `d77eea30b4ce4af2795e7b6fba975c5ae70d124025b963dee95e427f5befed6d`。[归档检查](https://github.com/shaklow/arch-erhai/actions/runs/49717331973)已从 Actions 下载该 ZIP，核对内核与头文件版本、两个 DTB、每版 963 个模块的摘要和分流结果。软件源使用 [my-arch-repo 最初的分流实现](https://github.com/shaklow/my-arch-repo/commit/a4d7c59abb25d1f0c98c85f04d7ea552e2f80df5)。
- [菜单检查](https://github.com/shaklow/arch-erhai/actions/runs/49716087493)验证索引解析、安装布局、看门狗和改动的四个 ARM64 编译单元。完整 EFI 链接与平板启动还需私有构建输入。

## 实机验收

- 单内核隐藏高级选项。切换系列、超时返回和单次引导后，检查默认项、触控、音量键和电源键。
- 用同系列更新覆盖旧版本，确认旧模块、头文件及旧启动目录已移除。另一个系列仍应正常启动。
- 验证索引损坏时的固定入口、恢复、剩余内核保护以及 Android 和 macOS 切换。
- 三系统每次增量更新都从 `scripts/prepare-unixnu.sh` 生成的目录构建，重新执行 `scripts/stage-unixnu-menu.py`。替换为原版 EFI 会失去子菜单。
