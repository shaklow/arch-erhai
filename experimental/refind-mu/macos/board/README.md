# OPD2413 板级构建（实验，不是刷机包）

这套代码为我的设备离线生成一对候选件：原路线 A 的 Mu 冷分派器仍是默认路径，只有用户主动在请求程序里确认，下一次冷启动才尝试进入独立的 UniXNU/macOS v0.12.2。默认 ESP 生成器不会安装请求程序或显示 macOS。Android、Arch 不需要任何 macOS 文件或分区。

## 分派与拒绝条件

- 冷路由保留 ABL 的 x0–x3、SP 和 DAIF；无请求、状态异常、未知槽位、恢复/关机充电或反馈不可信时，交还原 4.5.0 分派器。识别原 Android mailbox 时，Android 优先；不改原 AndroidBootPkg 和其请求。只有已辨识的单次 Mac 请求清除且回读成功后才交给额外的 v0.12.2 BootShim。两段都必须落在上游定义的窗口内。
- AArch64 EFI 请求程序（不是自动加载的驱动）复用固定类型的 provider；由冷路由提供同次启动证明，校验该版 ABL FDT 的 CVP 预留和 `_a` 参数、同一 FDT 指针、实际页映射、Android 请求的优先级、PMIC 身份/守卫。只用固定的 SDAM2 请求字节并回读，等待明确确认后才允许复位。不会尝试修复不明状态，不会修改 BootNext 或 A/B 槽。
- 请求前用 GPT UUID 和标准 EFI Hash2/BlockIo 只读核对设备上完整 boot_a，并核对 Mac ESP 三个固定文件的路径、长度和 SHA256；没有服务或身份不匹配就退出。未在 Erhai Mu 真机确认 FDT 服务、内存属性、Hash2、实体按键或复位保持。如果当前固件没有这些能力，保持入口关闭，不能把 QEMU 当成证明。

## 自有设备的离线输入

使用同一台 OPD2413、同一 ColorOS 版本、当前 A 槽保存的材料，不要上传原厂、Apple 或私有文件：

1. 使用已有 `installer/erhai-plan` 的设备记录，补上 `active_slot: a`；原厂槽 A `boot`、`init_boot`、`vendor_boot` 恢复归档与记录的版本一致。另给出同设备**完整已安装的锁定 Mu 4.5.0 boot_a**（96 MiB，含原 AVB 启动版本及安全补丁属性）。不能混用原厂备份和 Mu 备份，也不接受其他版本或未审查的封装。
2. 每个 UFS LUN 的 GPT JSON 按顺序给一个 `--layout`，须有原 Android、路线 A `esp`/`linux`，以及已分配的专用 `macos_esp`/`macos_nvram`/`macos`。提供同一次正常 A 槽启动的 **ABL 传入 FDT**，以及由它导出的 v0.12.2 物理内存 JSON；不要用通用内核 DTS 猜测分区或内存地址。
3. 提供目标机自有的 v0.12.2 完整私有 bundle（format 2、包含 `install.json`），另给路线 A 本地 FAT + 对应清单和固定的多内核包 ZIP。构建校验 ZIP、稳定/测试内核源和包内 kernel/DTB/modules、清单内 initramfs，以及 FAT 内各文件的 SHA；清单记录具体内容，不能拿相同 `uname -r` 的其它产物替代。
4. 本地生成 JSON 凭据：`purpose` 为 `OPD2413-ROUTE-A-LOCAL-CANDIDATE`，`active_slot` 为 `a`；`sha256` 的键为 `mu_boot`、`observation`、`fdt`、`stock_backup`、`bundle_manifest`（`install.json`）、`memory`、`route_manifest`、`route_image`；`gpt_sha256` 为按 `--layout` 顺序排列的哈希数组。用自己信任的 RSA/ECDSA 密钥 `openssl dgst -sha256 -sign "$KEY" -out "$SIG" "$RECEIPT"` 签名。凭据签名表示所有者核对并绑定了这批本地材料，不是设备厂商签名。

```sh
LAB=experimental/refind-mu/macos
python3 -B "$LAB/candidate.py" \
  --upstream "$V012_SOURCE" --mu-headers "$LOCKED_MU_HEADERS" \
  --mu-boot "$MU_BOOT_A" --stock-backup "$STOCK_A_TAR" \
  --observation "$DEVICE_JSON" --fdt "$ABL_FDT" --memory-map "$MEMORY_JSON" \
  --layout "$FIRST_GPT_JSON" --layout "$SECOND_GPT_JSON" \
  --bundle "$PRIVATE_MAC_BUNDLE" --arch-artifact "$LOCKED_ARCH_ZIP" \
  --route-manifest "$ROUTE_A_MANIFEST" --route-image "$ROUTE_A_FAT" \
  --receipt "$RECEIPT" --receipt-sig "$SIG" --trusted-public-key "$PUB" \
  --sign-key "$KEY" --out "$NEW_PRIVATE_OUTSIDE_REPO_DIR"
```

`--layout` 的次数以已保存的实际 UFS LUN 为准。工具只读取离线文件，输出到仓库外的新私有目录，不接触任何设备、不写分区或菜单。构建保留原 boot ramdisk 和 AVB 的版本、回滚索引、flags；候选的 AVB 算法为 NONE（散列核对，不是厂商签名），本地 `candidate.sig` 签的是候选哈希清单。这不是 Secure Boot 准入，也不要求改变设备安全设置。产物名保留 `NOT-FOR-DEVICE`，不能在硬件门槛未验收时使用。

## 已验证与下一道门槛

- 在合成 Android v4、真实锁定 Mu 壳/FD、测试用 v0.12.0 EFI 及假 `BOOT.BIN` 上完整运行 `--fixture`。此模式强制关闭冷路由写硬件能力和 EFI 请求，不能配合签名或用作真机产物。
- QEMU bare-metal 执行产物里的冷入口，验证换载地址后回原入口时 x0–x3、SP 和 DAIF 不变；QEMU AAVMF 验证 fixture 的独立请求程序拒绝。上游 SDAM 和 ARM64 策略检查覆盖模拟异常/Android 优先/一次性消费，不证明板上成功。
- 实机待验：先以本人只读材料构建候选；经单独批准的验收才可观察 Mu 提供的 FDT/Hash2/内存映射与当次分派相符、同一槽冷重置后的请求保持及消费、Android 请求优先及无请求 Android/Arch 回退、独立 macOS 交接及下次回路线 A。验证临时 RAM 启动不等于验证后续复位的 `boot_a`，也不能假定 ABL 会接受测试 ramdisk。任何一项不符即保持 Mac 入口关闭。
