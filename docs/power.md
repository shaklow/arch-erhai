# Erhai thermal and power checks

## 共享性能模式

从 `erhai-overrides 1-10` 起，Phonewave 桌面通过 TuneD 和 `tuned-ppd` 共用系统级性能模式。Denial 与 Noctalia 读写同一项 D-Bus 属性。首次默认均衡，后续由 `tuned-ppd` 保存用户的选择。插拔充电器不改变档位映射，应用临时请求的模式可能优先。沿用 Aleph2、CPU 调速器、GPU 动态调频、现有温控和充电设置。

| 档位 | CPU 0–5 下限 | CPU 6–7 下限 | GPU 最高频率 |
| --- | ---: | ---: | --- |
| 省电 | 384 MHz | 1017.6 MHz | 342 MHz |
| 均衡 | 1785.6 MHz | 1689.6 MHz | 沿用原值 |
| 性能 | 2918.4 MHz | 2841.6 MHz | 沿用原值 |

CPU 下限参考 [Ubuntu Erhai](https://github.com/yzddmr6/onepluspad-2pro-mainline/tree/c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a/packaging/erhai-device-support/tree/usr/lib/tuned/profiles)。空闲核心仍可休眠。省电档退出时由 TuneD 撤销 GPU 上限。高温时仍可能降频。不要同时运行旧的 CPU 临时测试脚本或其他调频工具。

### 现有设备

如果安装了 `power-profiles-daemon`，pacman 会提示由 `tuned-ppd` 替代。两者不能并行提供相同接口。TuneD 还与 TLP、auto-cpufreq 和 cpupower 服务冲突，已有自定义策略时先核对。升级后首次运行下列命令，后续随系统启动。无需更换内核。

```sh
sudo pacman -Syu
pacman -Q erhai-overrides tuned tuned-ppd
sudo systemctl daemon-reload
sudo systemctl restart tuned-ppd.service
systemctl is-active tuned tuned-ppd aleph2
tuned-adm active
```

当前桌面没有显示切换入口时，可直接使用系统总线。将最后一个参数换成 `power-saver`、`balanced` 或 `performance`。从 SSH 写入时可用 sudo。实际桌面按钮、性能档功耗与待机表现需要实机确认。

```sh
busctl set-property org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile s balanced
busctl get-property org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile
sleep 1
cat /sys/devices/system/cpu/cpufreq/policy{0,6}/scaling_min_freq
cat /sys/class/devfreq/3d00000.gpu/max_freq
```

依次切换省电、性能、均衡，检查 CPU 下限和 GPU 上限恢复情况。切换桌面后核对当前模式。异常时运行 `sudo journalctl -b -u tuned -u tuned-ppd`。要停用并防止桌面重新激活，执行 `sudo systemctl mask --now tuned-ppd.service tuned.service`，再核对频率。恢复时执行 `sudo systemctl unmask tuned.service tuned-ppd.service` 和 `sudo systemctl start tuned-ppd.service`。服务的映射文件仅在自身挂载命名空间内覆盖默认配置，不改写系统的 `/etc/tuned/ppd.conf`。

On the tablet, install the optional tools with `sudo pacman -Syu --needed erhai-tools` and run `erhai-power`. Images omit this package. From a source checkout you can also run `python3 scripts/inspect-power.py`. Save snapshots on battery, on USB power and during normal sustained use. The script reads sysfs and queries systemd without changing settings. A missing reading can mean insufficient access or an unloaded driver.

## What to check

- Check that `chg-thermal` lists `qcom-battmgr-charge` and the cooling device reports a maximum state of 7. The [Erhai device tree](https://github.com/denialwm/linux-perpetua/blob/33bffc9cfad959632ea50a6ecb0f81ad3e11b022/arch/arm64/boot/dts/qcom/sm8750-oneplus-erhai.dts) uses a board thermistor. Battery and case temperatures can differ. The separate [charging candidate](charging.md#optional-graded-cooling-test) has its own policy.
- Check the actual governor on each zone. The kernel defaults to step_wise. The battery zone requests user_space and includes a 60 °C hot trip and independent 68 °C critical trip. The 125 °C passive entry is a sentinel. These values are safety settings, never test targets.
- The [Phonewave source](https://github.com/denialwm/phonewave/tree/1165f504b58ba2c082a862ae7be33c68d2255c5c) mentions userspace thermal management. Review of the available services and [Arch build](https://github.com/shaklow/arch-erhai/actions/runs/49083086595) did not identify a dedicated governor process. If a zone reports user_space, identify its consumer on the device before changing policy. A service name alone cannot establish coverage.
- Check that sched_ext reports enabled with Aleph2 as the active scheduler. Compare this with aleph2.service, BTF availability and the CPU frequency governor (default schedutil). Aleph2 controls task placement. CPU and device frequency cooling use separate kernel mechanisms.
