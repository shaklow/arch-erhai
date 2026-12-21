#!/usr/bin/env python3
"""Record Erhai clocks and temperature, optionally trying Ubuntu's balanced CPU floors."""
import argparse
import csv
import fcntl
import os
from pathlib import Path
import signal
import sys
import time
from contextlib import contextmanager

FLOORS = {'policy0': 1785600, 'policy6': 1689600}


def is_erhai(compatible):
    # Device-tree string lists contain NUL-separated entries.
    return b'oneplus,erhai' in compatible.split(b'\x00')


def value(path):
    return path.read_text().strip()


def restore(path, before, trial):
    current = int(value(path))
    if current == before:
        return
    if current != trial:
        raise RuntimeError(f'{path} changed externally to {current}, check original {before}')
    path.write_text(f'{before}\n')
    if int(value(path)) != before:
        raise RuntimeError(f'Could not restore {path} to {before}')


@contextmanager
def cpu_trial(cpu):
    plan = []
    for name, target in FLOORS.items():
        policy = cpu / name
        path = policy / 'scaling_min_freq'
        original = int(value(path))
        if (value(policy / 'scaling_governor') != 'schedutil' or
                not original <= target <= int(value(policy / 'scaling_max_freq')) or
                target not in map(int, value(policy / 'scaling_available_frequencies').split())):
            raise ValueError(f'{name}: unsupported floor or conflicting CPU policy')
        if target != original:
            plan.append((path, original, target))
    if not plan:
        raise ValueError('Both floors already match the trial')
    changed = []
    try:
        for path, original, target in plan:
            print(f'{path}: {original} -> {target} kHz', file=sys.stderr, flush=True)
            changed.append((path, original, target))
            path.write_text(f'{target}\n')
            if int(value(path)) != target:
                raise RuntimeError(f'Unexpected readback for {path}')
        yield
    finally:
        errors = []
        for change in reversed(changed):
            try:
                restore(*change)
            except (ValueError, OSError, RuntimeError) as exc:
                errors.append(str(exc))
        if errors:
            raise RuntimeError('; '.join(errors))
        print('CPU floors restored', file=sys.stderr)


def sample(cpu, gpu, temp, seconds):
    writer = csv.writer(sys.stdout)
    writer.writerow(['elapsed_s', 'policy0_khz', 'policy6_khz', 'gpu_hz', 'gpuss0_mC'])
    start = time.monotonic()
    while (elapsed := time.monotonic() - start) < seconds:
        clocks = [value(cpu / p / 'scaling_cur_freq') for p in FLOORS]
        writer.writerow([round(elapsed, 3), *clocks, value(gpu / 'cur_freq'), value(temp)])
        sys.stdout.flush()
        time.sleep(0.1)


def stop(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('baseline', 'cpu-balanced'))
    parser.add_argument('--seconds', type=int, default=60)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 180:
        parser.error('Duration must be 1 to 180 seconds')
    if not is_erhai(Path('/proc/device-tree/compatible').read_bytes()):
        parser.error('Expected OnePlus Erhai')
    cpu = Path('/sys/devices/system/cpu/cpufreq')
    gpu = Path('/sys/class/devfreq/3d00000.gpu')
    temp, = [z / 'temp' for z in Path('/sys/class/thermal').glob('thermal_zone*')
             if value(z / 'type') in ('gpuss0', 'gpuss0-thermal')]
    print(os.uname().release, args.mode, 'GPU governor:', value(gpu / 'governor'), file=sys.stderr)
    if args.mode == 'baseline':
        sample(cpu, gpu, temp, args.seconds)
        return
    if os.geteuid():
        parser.error('cpu-balanced needs root')
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    with open('/run/erhai-gpu-trial.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with cpu_trial(cpu):
            sample(cpu, gpu, temp, args.seconds)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(str(error))
