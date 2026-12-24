# UniXNU 多内核管理

`arch-erhai-unixnu` 统一维护两个系列。Arch Advanced 子菜单需要带补丁的固件。含 macOS 的布局也可使用[预构建模式](unixnu.md#可选的免编译模式)的固定双入口，请先查看上游清单兼容性。日常内核升级不改 ESP。旧方案保存在 [archive/unixnu-single-kernel](https://github.com/shaklow/arch-erhai/tree/archive/unixnu-single-kernel)。

| 系列 | 文件和模块 | 使用场景 |
| --- | --- | --- |
| `linux-erhai` | `7.3.10-perpetua-erhai-2` | 默认安装，Ubuntu 快充、Denial PLC、双 DSI 共享 CTL 修复及 OPD2413 热敏 pinctrl / fbcon 修复 |
| `linux-erhai-lts` | `7.3.10-perpetua-erhai-lts-2` | 备用，沿用原主力版的 Denial 充电驱动（同步 OPD2413 热敏 pinctrl / fbcon 修复） |

两者都在正式源，独立更新。LTS 是项目备用系列的名称，两者当前均跟踪 Perpetua 7.3.10，未承诺 kernel.org 长期维护周期。默认版仅面向 [C.34 QBG](charging.md)。使用 BQ27Z561 或电量计类型不明时，不要切换到 Ubuntu 充电方案。

两个系列都包含 [MSM 队列优先级修复](perpetua.md)。升级后可按[图形对照测试](gpu-trial.md)检查混合负载流畅度。

## 菜单和默认项

平板开机时按住音量键打开菜单。选择 **Arch Linux** 启动默认内核。安装多个系列后，选择 **Arch Advanced** 查看各内核，星号标明默认项。Omokage 菜单用手写体显示 `Arch Linux` 和 `Arch Linux LTS`，底部状态栏随选中项显示完整内核版本。选择另一个系列只影响这次启动。选择 **Back** 或等待超时可返回主菜单。Android 与 macOS 仍由原来的选择器管理。

`boot-switch default linux` 设置默认操作系统。`erhai-boot set-default` 只更改 Arch 内部的默认内核。例子假定两个系列都已经安装。

```bash
sudo erhai-boot list
sudo erhai-boot set-default linux-erhai
sudo erhai-boot status
sudo erhai-boot verify
```

## 安装与更新

使用同一次通过检查的 ARM64 构建产物。首次部署遵循[根文件系统说明](unixnu.md#准备-arch-根文件系统)，只安装主力内核、引导工具和`erhai-firmware`。头文件按需安装。保留外部恢复备份，尤其是只有一个内核时。

两个系列都由 `[myarchrepo]` 提供，无需启用测试源。原 `linux-erhai` 从 `1:7.3.7-7` 起随常规更新切换到 Ubuntu 快充。希望继续使用 Denial 充电时，请安装 LTS 并将默认项设为 `linux-erhai-lts`。先检查[设备电量计](https://github.com/shaklow/arch-erhai/blob/arch-erhai-unixnu/docs/erhai-variants.md)并保留外部恢复备份。

```bash
sudo pacman -Syu --needed linux-erhai linux-erhai-lts
sudo erhai-boot list
sudo erhai-boot set-default linux-erhai
sudo erhai-boot verify
```

只用主力版可省略 `linux-erhai-lts`。编译外部模块时按需安装 `linux-erhai-headers` 和 `linux-erhai-lts-headers`。日后用 `sudo pacman -Syu` 更新。

可选的 [显示实验版](gpu-trial.md#显示测试内核) 仅在测试源提供，不参与默认安装。

旧 `linux-erhai-testing 1:7.3.7-3` 不会自动改名。以上检查通过后重启，核对 `uname -r` 与 `sudo erhai-boot status`，确认正在运行新系列且默认项已切换，再卸载旧包。如果装了测试版头文件，请在同一条命令里加上 `linux-erhai-testing-headers`。不再测试内核时可停用测试源，Mesa 已转入 ARM64 正式源。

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
