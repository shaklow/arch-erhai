# UniXNU 多内核测试分支

`arch-erhai-kernels` 的引导组件、内核和软件源改动需配套测试。正式源还在使用旧版包。不要混装两个分支的内核管理包。固件首次需要从适配过的 macOS v0.11.1 构建目录生成，后续普通内核升级不改 ESP。

| 系列 | 文件和模块 | 使用场景 |
| --- | --- | --- |
| `linux-erhai` | `7.3.7-perpetua-erhai-4` | 默认安装，使用 Denial 充电驱动 |
| `linux-erhai-testing` | `7.3.7-perpetua-erhai-testing-1` | 可选，使用 Ubuntu 快充和 Denial PLC。先核对 [C.34 QBG 条件](charging.md) |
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

使用同一次通过检查的 ARM64 构建产物。首次部署遵循[根文件系统说明](unixnu.md#准备-arch-根文件系统)，只安装主力内核、引导工具和私有固件。头文件按需安装。保留外部恢复备份，尤其是只有一个内核时。测试包尚未签名发布，须先验证构建来源和工件校验值。不要关闭 pacman 签名验证或把开发分支指向生产签名流程。

在已有新版主力内核的测试系统中，以 `TEST_PKG` 指定已核验的测试内核包，避免用通配符安装整个归档。测试版默认不安装。如需编译外部模块，同一事务加入相同版本的 `linux-erhai-testing-headers`。

```bash
sudo pacman -U "$TEST_PKG"
sudo erhai-boot verify
```

将来启用配套的签名源后，使用 `sudo pacman -Syu`。同名包替换旧文件，pacman 钩子会重新生成每个系列的 initramfs 并更新列表。手动修改启动参数或 initramfs 配置后运行 `sudo erhai-boot refresh`。不要在新内核启动前卸载仍在运行或设为默认的系列。先切换默认项、启动目标系列并核对 `uname -r`。卸载测试版时，如果还安装了对应头文件，需一并删除。

```bash
sudo pacman -R linux-erhai-testing
sudo erhai-boot verify
```

## 升级失败与恢复

`/usr/lib/erhai/series/<包名>` 记录每个包的内核版本。工具检查模块摘要、镜像、DTB、启动参数及 initramfs 中的模块目录，在 ext4 上生成新目录。只有文件全部通过验证后才切换 `/boot/erhai` 指针。`current` 和 `fallback` 使用硬链接，分别对应默认系列和另一已安装系列。只有一个系列时两者相同。菜单读取 `/boot/erhai/kernels.toml`，索引缺失或格式异常时保留固定入口。

pacman 提交和引导文件切换是两个步骤。钩子失败时旧启动文件可能已没有匹配模块。保持开机，检查磁盘空间、私有固件与软件包，必要时重装出错的系列，然后执行下列检查。验证失败时不要重启。

```bash
sudo erhai-boot repair
sudo erhai-boot verify
```

从旧 UniXNU 版本迁移时，先备份根分区和启动分区，在测试副本中安装配套引导、固定名内核和头文件，核对新菜单和模块。首次成功进入新系列后可用 `sudo bash scripts/retire-legacy-kernels.sh` 预览遗留的版本化 Perpetua 包。加 `--remove` 时脚本会再次验证启动文件及运行内核，并由 pacman 确认卸载。这一步只涉及历史命名方案。软件包缓存仍由 pacman 的缓存策略管理。

## 验收

- 单内核隐藏高级选项。切换系列、超时返回和单次引导后，检查默认项、触控、音量键和电源键。
- 用同系列更新覆盖旧版本，确认旧模块、头文件及旧启动目录已移除。另一个系列仍应正常启动。
- 验证索引损坏时的固定入口、恢复、剩余内核保护以及 Android 和 macOS 切换。
- 三系统每次增量更新都从 `scripts/prepare-unixnu.sh` 生成的目录构建，重新执行 `scripts/stage-unixnu-menu.py`。替换为原版 EFI 会失去子菜单。
