# Erhai 图形对照测试

从 `linux-erhai 1:7.3.7-8` 和 `linux-erhai-lts 1:7.3.7-2` 起，项目修正了同一硬件环内提交队列的优先级和数组索引。保留 Denial 的 80% 升频阈值、临近截止时间时提升一档的策略和温控限制。两个新系列都含修复，切换到新版 LTS 不能作为未修复的对照。

已安装 `erhai-overrides 1-10` 或更高版本的用户请直接使用[共享性能模式](power.md#共享性能模式)。不要在 TuneD 管理频率时运行下方 cpu-balanced 临时测试。

## 先检查混合负载

1. 若仍在旧内核，可先记录旧版结果。升级前保存 `uname -r`、Mesa 版本、合成器、输出模式、刷新率、电源状态和温度。已升级的设备无需为此降级。
2. 更新后运行 `sudo erhai-boot verify`，通过后再正常重启。确认 `uname -r` 与目标系列相符。保持相同 Mesa、会话和刷新率，避免把换内核和换显卡驱动放在同一轮。
3. 先测空闲桌面滚动和切换窗口，再让窗口化 Vulkan 应用保持渲染，同时重复相同操作。用固定窗口大小的 OpenGL 应用观察并发时的帧时间。确认后台 Vulkan 客户端仍在提交帧。每组重复三次并冷却到相近温度。若能记录逐帧时间，比较 P95、P99 和超出一帧预算的比例（144 Hz 约 6.94 ms）。单项 glmark2 或 vkmark 总分无法验证队列公平性。

## 显示测试内核

`linux-erhai-testing 1:7.3.7-10` 基于主力版 `linux-erhai 1:7.3.7-9`，同步 GLINK、电池初始化等待、温度和显示修复，保留 Ubuntu 快充、Wi-Fi 修复和独立的模块目录。仅在已确认适用主力版的 C.34 QBG 平板上测试。实机测试通过后，主力版从 `1:7.3.7-10` 起采用相同的[双 DSI 补丁](../kernel/dpu-shared-ctl.patch)。LTS 保持原样。使用主力版 -10 无需安装测试内核。

testing-10 与主力版 -9 对照时，仅显示控制器提交路径不同。沿用 testing-9 的双 DSI 视频模式优化，主接口调用共享 CTL 的刷新回调后，从接口才跳过重复写入。主接口因并发回写（CWB）等条件提前返回时，不记录为已刷新。独立 CTL、命令模式和原有合并刷新路径保持原样。testing-9 基于较早的主力版 -8，缺少本次同步的电池修复。测试版 -8 的 [525 MHz 临时升频实验](../kernel/gpu-testing.patch) 已停用。GPU 采样周期、80% 升频阈值和帧截止时间策略与主力版一致。

[主机回归测试](../tests/dpu/check.sh) 从打过补丁的源码提取提交和刷新函数，以模拟回调检查刷新次数。它无法验证硬件时序、面板或触控固件。未增加寄存器重试或屏蔽错误日志。

使用带 Arch Advanced 菜单的 UniXNU。先确认当前默认内核可启动、备份可用，并启用[签名测试源](https://github.com/shaklow/my-arch-repo#erhai-测试源)。将测试源放在正式源之后。先查看交易清单，避免改变图形栈干扰对照。

```sh
sudo pacman -Syu myarchrepo-erhai-testing/linux-erhai-testing
sudo erhai-boot list
sudo erhai-boot verify
```

确认列出 `7.3.7-perpetua-erhai-testing-10`，默认项仍是原有内核。验证失败时不要重启。重启按音量键，选择 **Arch Advanced → Arch Linux Testing**，进入系统后用 `uname -r` 核对。无需改变默认内核。保持相同的性能模式和刷新率，不叠加临时调频，对照主力版测试连续滚动、切换应用、触控及熄屏唤醒。下一次正常重启即回到原默认内核。确认已退出测试版后可用 `sudo pacman -R linux-erhai-testing` 移除，若装有对应头文件需同时移除。

### 分开记录超时与花屏

分别在主力版和测试版记录相近亮屏时长、同一刷新率及同一桌面会话下的异常。记录花屏时间、触摸或笔是否同时失灵。可以用外部相机与合成器截图对照，避免公开私人内容。出现异常时先保存日志，再尝试正常熄屏和亮屏。若重启后采集上次启动，使用 `-b -1`。

```sh
uname -r
sudo journalctl -k -b -o short-iso-precise --no-pager -g 'vblank timeout|wait for commit done|Recover for fw reset|error flag raised|reset the display pipe|underrun|GPU fault|SMMU.*fault'
```

`vblank timeout: 400000` 表示等待 CTL 刷新结束时 DSC 位仍置位。同一提交可能有多条超时记录。触控的 `Recover for fw reset, FD` 表示驱动进入看门狗恢复流程。两种日志没有必然对应关系。若超时减少但仍花屏，优先查看触控恢复时间、面板错误标志与显示重新初始化，避免直接归因于 GPU 调频。

## 临时测试 GPU 调频

保持同一个平衡或性能模式，关闭省电模式，测试中不要切换配置或同时运行其他调频工具。GPU 测试保留 simple_ondemand、CPU 设置和 GPU 上限。每次只选一条命令，重复相同的桌面操作。

```sh
python3 scripts/erhai-gpu-trial.py baseline --seconds 180 > gpu-stock.csv
sudo python3 scripts/erhai-gpu-trial.py gpu-poll-10 --seconds 180 > gpu-10ms.csv
sudo python3 scripts/erhai-gpu-trial.py gpu-min-342 --seconds 180 > gpu-342.csv
sudo python3 scripts/erhai-gpu-trial.py gpu-min-525 --seconds 180 > gpu-525.csv
```

先对比默认 50 ms 和 10 ms。驱动也用采样周期计算短时升频的持续时间，缩短周期未必更流畅。后两轮保留 50 ms，分别把最低频率从 160 MHz 提高到 342 和 525 MHz，注意温度和功耗。CSV 约每 100 ms 记录频率和温度，不能直接反映逐帧耗时。

脚本确认写入后才开始计时。到时或收到 Ctrl+C、SIGTERM、SIGHUP 会尝试恢复并检查，强制杀进程可能跳过恢复。待桌面空闲后用 `cat /sys/class/devfreq/3d00000.gpu/{polling_interval,min_freq}` 确认恢复到 50 和 160000000。读回异常时先停止后续测试。

## 单独测试 CPU 最低频率

在同一新内核上，从项目根目录运行以下两轮。每轮默认 60 秒，期间重复相同的操作。CSV 由当前用户的 shell 写入。

```sh
python3 scripts/erhai-gpu-trial.py baseline > baseline.csv
sudo python3 scripts/erhai-gpu-trial.py cpu-balanced > balanced.csv
```

第一轮只读。第二轮参考 [Ubuntu 均衡模式](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a/packaging/erhai-device-support/tree/usr/lib/tuned/profiles/erhai-balanced/tuned.conf)，仅把 policy0、policy6 的最低频率设为 1785600、1689600 kHz。脚本要求 schedutil、对应频点和足够的当前频率上限。遇到不匹配会退出，不修改上限或调度器。温度异常时按 Ctrl+C 停止。

正常结束、Ctrl+C、SIGHUP 或 SIGTERM 会尝试恢复原值。遇到其他服务同时修改时，脚本保留外部设置并报告原值。强制杀进程可能中断恢复，可核对终端打印的原值和 `/sys/devices/system/cpu/cpufreq/policy{0,6}/scaling_min_freq`。没有持久配置。CSV 每约 100 ms 记录 CPU、GPU 频率和 gpuss0 温度，无法替代逐帧时间测量。

## 单变量 GPU 测试补丁

以下两个候选只存放在 `tests/gpu`，未加入任何正式构建。各自从相同的优先级修复版开始，CPU 保持原值。先完成前两轮，再分别测试每个候选的尾部帧时间、功耗和温度。

- [threshold-65](../tests/gpu/threshold-65.patch) 只将升频阈值从 80% 降到 65%，保留 Denial 的其他调频逻辑。
- [deadline-2x](../tests/gpu/deadline-2x.patch) 只把截止时间前尚未完成的 fence 的升频请求改成当前频率的两倍，仍受实际可用频点和温控上限约束。

开发者可在干净的锁定 Perpetua 源码上分别运行 `git apply --check` 检查候选。实验构建须使用独立版本和模块目录，勿覆盖已签名内核。这两个候选与上述 525 MHz 实验相互独立。
