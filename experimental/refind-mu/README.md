# 路线 A：Mu-Silicium → 原版 rEFInd

> **独立实验分支，未通过 OPD2413 实机验证。** 这里的脚本仅在主机上构建离线测试文件，不连接设备，不改当前 ESP、boot_a/boot_b、GPT、系统默认项、软件源或发布流程。不要把测试镜像刷到平板；也不要在正在使用的 UniXNU 三系统环境上套用本布局。

## 引导链与取舍

| 层 | 第一阶段实现 |
| --- | --- |
| 设备入口 | Qualcomm ABL → Omarchy Erhai 4.5.0 携带的 Mu-Silicium。只锁定和审核 **已有 Erhai 二进制**，不生成新 Android boot 镜像。 |
| 菜单 | 原版 `EFI/BOOT/bootaa64.efi`（锁定的 ARM64 rEFInd 0.14.2），配最小手写菜单。默认选中 **Arch stable**，但实验期不开自动倒计时；Testing 仅显式提供配套 initramfs 时出现。禁止自动扫描、选项编辑和记住上次启动项。 |
| Arch | rEFInd 直接加载同一实验 ESP 上的 `EFI/ArchErhai/<系列>-<发行版>.efi`。内核、专属 DTB、initramfs、命令行都在 UKI 内。Linux 自己用 `root=PARTUUID=… rootfstype=ext4` 挂载根分区。 |
| Android | 手动条目直接加载原 ESP 中逐字节保留的 `EFI/android/AndroidBootPkg.efi`。不生成替代 Android 加载器，不改槽位。实际能否返回当前 Android 槽位仍待实测。 |
| macOS / Windows | 无设备入口、无依赖、无扫描。[macOS v0.12.0 可选交接原型](macos/README.md)独立进行离线验证，真实入口保持关闭。不复用旧分派器、旧 BootShim 或 UniXNU 实验桥。Windows 仅为未来方向。 |

第一版有意把 UKI 放在 FAT32 ESP，不沿用 [归档路线](https://github.com/shaklow/arch-erhai/tree/archive-uki-refind) 的 ext4 `/boot` 扫描。这样能先排除 EFI ext4 驱动兼容性。测试镜像使用原参考容量 300 MiB、4 KiB 逻辑扇区和 4 KiB 簇，并保留至少 16 MiB 余量；实际 ESP 如不匹配，计划检查会停止，不会尝试调整分区。Linux 本身仍使用 ext4。实验不会安装 `erhai-boot`、`boot-switch` 或 pacman 自动更新钩子。

## 锁定与适用性

- 当前 Arch 基线 [arch-erhai-kernels @ 3137586](https://github.com/shaklow/arch-erhai/tree/3137586a88fa56289d7fc28675432bd9aef2e516)。重用其 stable/testing 的版本化内核、DTB、模块和 [rootfs 构建](../../scripts/build-rootfs.sh)，复用已归档且仍在树中的 `boot/uki/build-initramfs.sh`、`installer/erhai-plan` 的离线布局与备份检查。
- [Omarchy 4.5.0](https://github.com/TheMojoMan/oneplus-erhai-omarchy/releases/tag/4.5.0) 的完整安装 ZIP 和 bootpatch ZIP 仅作为已锁定字节输入。两份里 `ERHAI_UEFI.fd`、`Mu-erhai.img` 哈希一致；安装器内部 ESP、原配置、rEFInd、AndroidBootPkg 和少量原主题文件也逐项比对。原配置、旧 ext4/Btrfs EFI 驱动、第三方安装器和 bootpatch 工具不会复制进实验镜像。不会执行归档中的任何代码。
- [Omarchy 维护仓库](https://github.com/TheMojoMan/oneplus-erhai-omarchy)有 Erhai 软件包更新，但上游对中国版兼容机型的标注不是 OPD2413 实测证明。公开 [Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium) 活跃，也不等于包含这个 Erhai 版本。`sources.lock` 的 `mu_silicium.source_ref` 没有精确源码版本；**已验证二进制来源与摘要，不能声称固件可由确定的源码复编、板级适配已验证，或从最新版通用固件替换即可**。
- 普通 UniXNU 构建与发布文件保持原样；本目录的构建只读取 `mu_silicium`、`refind` 两组引导锁定，不需要 macOS、Apple 文件、UniXNU 固件或任何 UniXNU 执行环境。

## 离线复现

在 Linux 主机准备 Python 3.11+、dosfstools、mtools、zstd、dtc（fdtget）、mkinitcpio（lsinitcpio）、支持 `inspect --json=short` 的 ukify，以及可用的 AA64 systemd stub。不需要编译 Mu 或 rEFInd。

1. 使用已保存的 OPD2413 Android 观测 JSON、实际 GPT 的 `sfdisk --json` 快照分别确认 `linux` 和 `esp` 的**不同 PARTUUID**。ESP 类型必须是 EFI System，根分区是 Linux filesystem 或 ARM64 root。跨 LUN 时重复 `--layout`。工具只读这些文件，不探测设备。
2. 在单独的离线 Arch ARM64 快照安装/解包经过核验的 `linux-erhai` 及可选 `linux-erhai-testing`，仅使用同批内核包。不要混装正式源旧包或 UniXNU 引导包。以 native ARM64 环境或隔离 ARM64 虚拟机运行 `boot/uki/build-initramfs.sh`，输入为对应 `usr/lib/erhai/kernels/<kernelrelease>` 与 `ERHAI_MODULE_ROOT` 所指的模块根。需要设备早期固件时，先在构建环境核验并安装本项目的本地固件包，再按脚本的 `--with-firmware` 检查。不要把设备固件发布到 Git。
3. 将锁定的 Omarchy 两个 ZIP 和自行校验的 AA64 stub 放在本地，**不要运行 ZIP 中的安装器**。从仓库目录执行：

```bash
LAB=experimental/refind-mu
python3 -B -m unittest discover -s "$LAB"

plan=(--observations "$OBS_JSON" --layout "$GPT_JSON"
      --root-partuuid "$ROOT_PARTUUID" --esp-partuuid "$ESP_PARTUUID")
python3 -B "$LAB/route-a.py" plan "${plan[@]}"

stage=(--snapshot "$OFFLINE_ROOT" --stub "$AA64_STUB"
       --stable-initrd "$STABLE_INITRD" --out "$NEW_OUTPUT_DIRECTORY")
# 确实需要 testing，且快照也持有对应内核、DTB 和模块时：
# stage+=(--testing-initrd "$TESTING_INITRD")

python3 -B "$LAB/route-a.py" build "${plan[@]}" "${stage[@]}" \
  --installer "$OMARCHY_INSTALLER_ZIP" --bootpatch "$OMARCHY_BOOTPATCH_ZIP"
python3 -B "$LAB/route-a.py" verify "${plan[@]}" "${stage[@]}"
```

输出是 `ESP/` 文件树、`route-a-NOT-FOR-DEVICE.img`、`manifest.json`。校验板号、分区标识、完整模块与依赖索引、UKI 四个输入、ARM64 PE、仅手写菜单、空间和整个 FAT 文件清单；镜像每个文件均读回核对。`verify` 必须用同一份可信快照、已核验的 stub 与 initramfs；离线校验和不是 Secure Boot 签名。构建先在新目录完成校验，再原子发布到新的本地输出名，不会覆盖已存在的文件或结果。

## 已完成的离线验证

- 17 项路线 A 测试及原分支 60 项回归通过。Arch Erhai [多内核工件 16962417294](https://github.com/shaklow/arch-erhai/actions/runs/49716752744/artifacts/16962417294) 的 ZIP 摘要为 d77eea30b4ce4af2795e7b6fba975c5ae70d124025b963dee95e427f5befed6d。使用其中真实的 7.3.7-perpetua-erhai-4、7.3.7-perpetua-erhai-testing-1、各自 DTB 和完整模块，配 Debian 257.13 AA64 stub（SHA-256 2ca0d2b4e21d10dd67acf564e58570b6d36359e6d9e9aba43d50fc57996dcf94），验证单 stable 和双内核 ESP。先用合成 initramfs 完成格式检查，再用通过 SHA-256 和签名验证的 [Arch Linux ARM 根文件系统](../../sources.lock)，在断网 ARM64 QEMU 客体中运行原项目的 mkinitcpio 脚本，为两条实际 ABI 各生成一个真实、约 17 MiB 的 zstd initramfs。客体与主机的 lsinitcpio 清单逐字节一致，包含 init、systemd 与匹配 ABI 的模块目录。换入这两个 initramfs 后再次成功生成并读回核验单、双 UKI 镜像。分区记录仍是**合成 GPT/PARTUUID**，未包含目标机的私有固件或系统数据，不能刷机。
- QEMU 10.0.13 AArch64 + AAVMF 在 4 KiB 虚拟块设备上运行**实际锁定的 rEFInd**。已观察 stable 默认位置、Testing 和 Android 两个备选项及键盘导航，图形模式中 stable 是 Arch 图标、testing 是企鹅图标。在单独的镜像副本里，把两个 UKI 临时替换为只显示标记的 ARM64 EFI；从菜单选择 stable 或 testing 均执行了对应路径的标记。完整性检查也拒绝了这个被替换的镜像。这里验证的是菜单和 FAT 路径，不是 Qualcomm/Mu 固件、真实触屏、Android handoff 或 OPD2413 内核启动。未在 QEMU 执行 AndroidBootPkg。
- 对照 stock 与新 ESP 的 FAT32 结构：原始镜像为 76,615 个 4 KiB 数据簇，新镜像为 76,618 个；双内核真实 initramfs 样本占 38,291 个簇，约 150 MiB 可用；单 stable 占 19,187 个簇。换用实际设备配置或私有固件时重新核对容量与来源。

可在通用 AArch64 QEMU 用独立的 AAVMF CODE/VARS 副本和一个虚拟 FAT 镜像复验菜单。关闭网络，给虚拟磁盘配置 4096 字节逻辑/物理扇区，启用 ramfb、xHCI 和 USB 键盘，不附加真实磁盘。不要将这个结果当作 Erhai 的硬件仿真。

## 真机前的限制与回退

- 真实 OPD2413 仍需确认现有 ColorOS/ABL、活动槽、可恢复的 boot 三件套、每个 UFS LUN 的分区类型、扇区及分区 GUID。256 GiB 与 512 GiB 布局各自检查，不能互换备份或照抄偏移。已有 UniXNU/macOS 布局（例如 `macos_esp` / `linux_rootfs`）不是本实验预期布局。
- 先留独立的 Android 用户数据备份、原 GPT、原/备用 boot / init_boot / vendor_boot（两槽各自对应）、原 ESP、Arch 根和旧内核/模块。用 `installer/erhai-plan verify-backup` 检查当前槽的归档；它不等于备份覆盖性或可用恢复路径。确认确实可从外部恢复，再单独授权下一步。禁止清除保护、锁回 bootloader 或尝试按第三方安装器批量覆盖。
- 先用不写分区、已经单独验证可返回 Android 的临时启动方式确认 Mu 能看到指定 FAT32 ESP。若设备只能通过改变现有 boot 才能进实验菜单，停在这里另行审查，不在本分支自动处理。
- 真机菜单核对：方向/触摸/音量键、默认 stable 选中、无自动倒计时、testing 仅手动、Android 可达。进 stable 后核对 `uname -r`、`cat /proc/cmdline`、`findmnt /`、设备树型号、EFI 内存图、保留内存、UFS、显示和看门狗。**直接 UKI 没有 UniXNU 的运行时 FDT 移植**；内置 DTB 不能被当作 ABL 活树或双系统可用的证明。重点实查内存/保留区及 Gunyah 看门狗；若出现不匹配，停止实验而不是忽略错误。Android 单独验证按键与冷/热返回、槽位和用户数据保持，再测 testing。
- 回退时恢复**相配的一整套**旧 ESP 和 Arch 根/模块快照，必要时按已演练的外部恢复路径恢复相同 ColorOS/槽位的原 boot。原机不触碰即不需要回退。`linux-erhai` 是同名包，升级可能移除旧模块，光把旧 UKI 放回来不算可启动回退。Testing 也不是 stable 的备份。未经实机验收不启用自动更新，不把工件推到软件源。
