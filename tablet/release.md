**仅限 OPD2413，实验版，未实机验证。全新安装会清空设备数据并重新分区。请先完整备份并确认 Android 快照合并已结束。**

下载 installer.img 和 SHA256SUMS，校验后在 bootloader fastboot 执行 `fastboot boot installer.img`。在平板选择含 Linux 的布局并连接 Wi-Fi，安装器会自动下载 Arch Linux ARM、Denial 桌面、内核和固件，macOS 文件直接从 Apple 获取。其余附件供安装器在线下载。请保持供电。请勿把本镜像直接刷入 boot 分区。

从 v0.13.x 保留数据升级请用电脑端 update。安装本版本后，后续版本支持在 macOS 菜单栏状态应用（`erhai-update`）中直接下载并更新至本仓库的对应发布。平板“重装 macOS”会清空 macOS 数据。请勿用全新安装更新现有系统。

基于 [yzddmr6 v1.3.0](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/v1.3.0)，使用 [Omokage](https://github.com/CECHAMO81/Omokage_Grub_Theme) 和 Aa 玫瑰庄园体菜单字形（仅非商业用途）。详见仓库 docs/unixnu.md 和 firmware/omokage/README.md。
