# 路线 A 的可选 macOS 入口

> **原型通过离线验证，实机入口保持关闭。** 已同步官方最新 `v0.12.0` **预览版**，本目录只提供请求端、冷启选择策略和只读兼容审计。不会生成可以刷写的联合 boot 镜像或设备菜单；没有私有 Apple/厂商设备数据提交。Android + Arch 不读取 macOS 任何文件，即使设备没有 macOS 分区也仍按原路线 A 工作。

## 具体实现

- 默认链没有改动：原 ABL 和 Mu-Silicium/Android 分派器 → **原版 rEFInd** → Arch UKI 或原版 AndroidBootPkg。`route-a.py`、正式工作流、默认项、现有 ESP 和槽位保持原样。
- 未来可选链：rEFInd → `Request.NOT-FOR-DEVICE.efi` 对应请求程序 → Mu 的同次会话 provider → 写入、回读已验证的 **PMIC SDAM2 单次请求** → 冷重启 → 同一确定的 A 槽进入经核验的冷启分派器 → 清除并回读请求 → 独立 `v0.12.0` BootShim/UEFI 接管，使用专用 `macos_esp` 和其原版加载器。macOS 不直接在 Mu 内启动；下一次没有请求的普通启动仍走路线 A。
- `MacAbi.h` 定义固定能力协议，不接收自定义目标、EFI 路径、MMIO 地址或系统默认项。`Request.c` 查找能力，缺少协议立刻拒绝；有能力也要用户在限时内按 **M**。`Provider.c` 在确认时重读真实状态并核对仅能使用一次的本次会话值。实际设备上承担读写和重启的板级回调**尚不存在**；仅 QEMU fixture 注册模拟 provider。
- `MacPolicy.c` 用上游 `stage0_sdam_request_write/read/clear` 和 `stage0_emit_handoff`，不改 guard 值。拒绝槽位不明/B 槽、充电或恢复模式、未知 Android 请求状态、已有/残缺请求、坏 guard、触发暂停阈值、不可确认写入。在有效 macOS 请求与已判定的旧 Android 请求冲突时，只取消 macOS 请求，把 Android 完全交回原分派器；在无能力或不可读时不写。清理失败不选择 macOS。重启服务异常返回时，只尝试清理属于本请求的字节；若无法确认则本次禁用 provider。进入 Mac 环境的记录与请求保存在不同位置，清除成功后才交付上游核对过的同次启动 handoff。
- **真机关卡不是一个可在 JSON 改成 true 的选项。** `preflight.py` 即使所有可做的离线核对通过，仍报告 `macos_enabled: false`。现在没有经审计的 stock Mu provider，也没有把这份冷启策略接入当前 ABL、同时验证了恢复路径的外层路由器。不会把实验 app 放进 Route A 的 ESP。

## 为什么不沿用旧实现

[归档多启动 108cf161](https://github.com/shaklow/onepluspad-2pro-macos/tree/108cf1613b4922fa5548bbbd7042e16b49c55704) 为旧版补丁 boot_a 设计：它找到 AndroidBootPkg 的三条常量指令，把 Android 请求替换成另一种暖重启内存标记，然后在 Mu 之前抢先消费请求并跳到追加的 BootShim。旧分区名为 `macos_root` 和 `macos_data`。这不等于当前原版 AndroidBootPkg 会写新的 SDAM2，也不等于锁定的 Mu 或 ABL 会消费它。这里没有改写 AndroidBootPkg、猜测 MMIO 地址、写 BootNext 或切换 A/B 槽位。

[上游 v0.12.0 预览版](https://github.com/yzddmr6/onepluspad-2pro-macos/releases/tag/v0.12.0) 固定为提交 `a7d97d915a5b6a8b1b5a2fd35abec824da023beb`。对比 v0.11.1，Stage 0、SDAM2/FDT 状态机和 `BootHandoff.h` 内容相同，`boot-hook.py` 和安装/更新工具已改。该 Release 没有现成固件附件；本实验只同步上游源码，不动用户 macOS fork 或 Arch 的其它分支/锁。上游普通安装器不认路线 A 并存布局，`tools/install update`（含新版 `update-1`）也可能停车并重挂 `boot_a`；**不要对路线 A 用通用安装/更新流程**。

## 复制离线检查

需要 Linux、Python 3.11+、GCC、Clang、LLD、LLVM、make 和 Git。可选 QEMU AArch64、AAVMF、dosfstools、mtools。准备已固定的 Mu Basecore 源码 `cfb93724a06ff86ff5ba971413368a7809ee42a5`（仅用于 UEFI 头文件）。这些检查不读真实设备，也不需要 Apple 输入。

```bash
LAB=experimental/refind-mu/macos
W=$(mktemp -d)
git clone --depth 1 --branch v0.12.0 \
  https://github.com/yzddmr6/onepluspad-2pro-macos.git "$W/mac-src"
bash "$LAB/check.sh" "$W/mac-src" "$MU_HEADERS" "$W/check"
# 可选：在 QEMU 中用独立的 AAVMF 变量副本，验证实际 EFI 程序。
python3 -B "$LAB/check-qemu.py" "$W/check" "$W/qemu" \
  --code "$AAVMF_CODE" --vars "$AAVMF_VARS"
```

`check.sh` 只产生 `NOT-FOR-DEVICE` 测试组件。冷启策略同时编译独立的 AArch64 目标文件和模拟寄存器测试程序；后者可用 `qemu-aarch64` 执行。EFI fixture 使用同一 provider 和相同请求程序，模拟重启时使用不同会话再检查请求。QEMU 测试不会运行板级重启或 macOS。`AAVMF_CODE` 指向允许未签名测试程序的非 Secure Boot AAVMF；这不是要求关闭真机任何安全保护。

## 有本机资料时的只读预检

最少可以只传 `--upstream` 比对锁定源码。以下均为**本地已保存文件**，可按已有情况逐步补足。返回码 3 表示审计完成但 macOS 仍关闭；1 表示发现错配。没有 `--enable`、没有接设备的命令。

```bash
python3 -B "$LAB/preflight.py" --upstream "$W/mac-src" \
  --observations "$SAVED_DEVICE_JSON" --stock-backup "$STOCK_SLOT_A_TAR" \
  --layout "$SAVED_GPT_JSON" --route-manifest "$ROUTE_A_MANIFEST" \
  --mu-boot "$SAVED_MU_PATCHED_BOOT_A" \
  --bundle "$PRIVATE_V012_BUNDLE" --memory-map "$SAVED_TARGET_RAM_MAP"
```

- `SAVED_DEVICE_JSON` 是原 `erhai-plan` 的型号/ColorOS 只读记录，补入已确认的 `"active_slot": "a"`。原厂 Android 恢复归档仍用 `erhai-plan verify-backup` 核对副本；`--mu-boot` 则另行指向本机实际 **Mu 补丁版**备份，不是原厂备份。预检看 Android v4、AVB（若有只核对结构和摘要，不承诺签名验证）、原 Android entry、精确 Mu 分派代码/FD、源映像布局；不接受旧选择器、别的 Mu 或尚未审查的 LZ4 变体。
- `--layout` 可以重复给每个 UFS LUN。要求已有互不混用的路线 A `esp`/`linux` 和原 Android `userdata`，以及三个已经独立预留的 v0.12.0 分区：`macos_esp`（EFI System，1 GiB）、`macos_nvram`（上游专用类型，8 MiB）、`macos`（APFS 类型且满足容量）；三块 Mac 分区必须在匹配的 4 KiB UFS LUN 上。保留原 Android 或 Arch 不代表可以照搬 256/512 GB 的偏移。没有这些分区时预检拒绝，**不重新分区**。
- 私有 Mac 环境须与同机内存表匹配。预检查完整包（format 2）的 `BootShim`、`UniXNU.efi`、`BOOT.BIN`、菜单、版本、角色 SHA 和专用存储大小，不运行安装器。源映像窗口计算校验原 Android+Mu 仍在自己的区间、拟议的 64 KiB 路由器和 2 MiB 对齐的 v0.12.0 shim 不超出 DTB/initrd 窗口；这只验证已保存输入的**装载范围**，不是对 ABL 寄存器、映射、签名、Apple 信任链或硬件 ABI 的证明。不要上传这些私有输入。

## 已验证和剩余条件

- 基于 v0.12.0：上游 Stage 0 的 7,907 个断言、新策略的 384 个断言（x86 主机及 ARM64 QEMU）、13 项只读审计测试。上游 21 项 boot、56 项模拟安装器回归和路线 A 17 + 60 项基线回归均通过。执行器与 LeakSanitizer 的 ptrace 冲突下只关闭了泄漏扫描，未放宽固件检查。
- 用上游脱敏 DTB 的 RAM 数据和锁定开源源码完整链接 v0.12.0 的 AArch64 `UniXNU.efi`、Mu 固件和匹配的 BootShim。用该 **fixture**、合成 GPT/BOOT.BIN 和原版锁定 Omarchy FD/分派器字节做了完整只读预检；结果仍为关闭。合成 BOOT.BIN 不是 XNU 或 macOS 产物。
- AAVMF 中无 provider 的真实 EFI 程序拒绝；模拟 provider 中取消不写，确认后模拟重启恰好消费一次，下一次选择回 Route A。没有测 PMIC 的实际跨复位保持、物理键、Android 重启路由或真实 macOS。
- **下一道门槛（已新增板级候选构建，仍未实机验证）**：先在用户自己的环境保留与当前槽和 ColorOS 一致的原版/补丁版启动备份、两个 ESP、完整 GPT、Arch 与 macOS 数据。在保持默认路线 A 的前提下，使用[板级候选流程](board/README.md)核对同机材料和同次启动证据、活动/下次槽位一致、原 Android 请求优先和冷重启回退；再用私有 v0.12.0 环境在 OPD2413 上单独验收。候选已包含独立的 AArch64 板级请求程序和冷路由；在锁定 Mu 不提供所需服务、证据不匹配时仍拒绝。只有已有备份、内存表或一个能启动的 macOS 包并不能证明板上支持。临时 RAM 启动也不能证明下一次冷启动仍使用同一外层路由器。完成这些之前，不显示 macOS，不改 `boot_a`，不刷新软件源。
