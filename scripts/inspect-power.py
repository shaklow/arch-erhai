#!/usr/bin/env python3
"""Read Erhai thermal, scheduler and charging state without changing policy."""
from pathlib import Path
import shutil
import subprocess


# Keep the snapshot limited to power diagnostics across candidate versions.
CONTRACT_FIELDS = {
    'graded', 'cooling', 'thermal_fault', 'verified_fcc_ua',
    'floor_low', 'floor_valid', 'floor_recovery', 'plc_active',
    'protocol', 'state', 'pump', 'fixed_pd_mv', 'qc_mv', 'vbus_mv',
    'btb_hot', 'btb_valid', 'buck_enable', 'buck_error', 'buck_time_limited',
}


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return "unknown"


def snapshot(root):
    thermal = root / "class/thermal"
    scheduler = root / "kernel/sched_ext"
    yield f"sched_ext {read(scheduler / 'state')} ops={read(scheduler / 'root/ops')} BTF={(root / 'kernel/btf/vmlinux').exists()}"
    for p in sorted((root / 'devices/system/cpu/cpufreq').glob('policy*')):
        yield f"{p.name} {read(p / 'scaling_governor')} max_kHz={read(p / 'scaling_max_freq')}"
    zones = sorted(thermal.glob('thermal_zone*'))
    if not zones:
        yield "No thermal zones visible"
    for z in zones:
        policy = read(z / 'policy')
        devices = [read(link / 'type') for link in sorted(z.glob('cdev[0-9]*')) if link.is_dir()]
        yield (f"{z.name} {read(z / 'type')} mC={read(z / 'temp')} "
               f"policy={policy} devices={','.join(devices) or '-'}")
        if policy == 'user_space':
            yield "  Check which userspace service handles this zone"
    found = False
    for c in sorted(thermal.glob('cooling_device*')):
        kind = read(c / 'type')
        found |= kind == 'qcom-battmgr-charge'
        yield f"{c.name} {kind} {read(c / 'cur_state')}/{read(c / 'max_state')}"
    if not found:
        yield "qcom-battmgr-charge cooling device not visible"
    state = read(root / 'class/power_supply/sc8547-svooc/device/ufcs_session')
    if state in {'disabled', 'idle', 'transition', 'active'}:
        yield f'ufcs_session={state}'
    for contract in sorted(root.glob('class/power_supply/*/charge_contract')):
        fields = [item for item in read(contract).split()
                  if '=' in item and item.split('=', 1)[0] in CONTRACT_FIELDS]
        if fields:
            yield ' '.join(fields)


if __name__ == '__main__':
    for line in snapshot(Path('/sys')):
        print(line)
    if shutil.which('systemctl'):
        for unit in ('aleph2', 'power-profiles-daemon', 'tuned-ppd', 'thermald'):
            result = subprocess.run(['systemctl', 'is-active', unit + '.service'],
                                    capture_output=True, text=True)
            print(unit, result.stdout.strip() or 'unknown')
