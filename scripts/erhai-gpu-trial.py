#!/usr/bin/env python3
"""Record Erhai clocks and temperature during a timed, single-policy trial."""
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

GPU_TRIALS = {
    'gpu-poll-10': ('polling_interval', 10, 'ms'),
    'gpu-min-342': ('min_freq', 342000000, 'Hz'),
    'gpu-min-525': ('min_freq', 525000000, 'Hz'),
}


def is_erhai(compatible):
    # Device-tree string lists contain NUL-separated entries.
    return b'oneplus,erhai' in compatible.split(b'\x00')


def value(path):
    return path.read_text().strip()


def wait_value(path, target):
    deadline = time.monotonic() + 2
    while True:
        actual = int(value(path))
        if actual == target:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(f'{path}: expected {target}, still {actual} after 2s')
        time.sleep(0.02)


def set_floor(path, target):
    # cpufreq_notifier_min schedules policy->update on a workqueue.
    path.write_text(f'{target}\n')
    wait_value(path, target)


def restore(path, before, trial):
    current = int(value(path))
    if current not in (before, trial):
        raise RuntimeError(f'{path} changed externally to {current}, check original {before}')
    # Cancel a pending request even if interrupted before its first readback.
    set_floor(path, before)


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
            changed.append((path, original, target))
            set_floor(path, target)
            print(f'{path}: {original} -> {target} kHz confirmed', file=sys.stderr, flush=True)
        yield
    finally:
        failure = sys.exc_info()[1]
        errors = []
        for change in reversed(changed):
            try:
                restore(*change)
            except (ValueError, OSError, RuntimeError) as exc:
                errors.append(str(exc))
        if errors:
            cause = f'Trial stopped: {failure!r}. ' if failure else ''
            raise RuntimeError(cause + 'Restore failed: ' + '; '.join(errors))
        print('CPU floors restored', file=sys.stderr)


@contextmanager
def gpu_trial(gpu, mode):
    name, target, unit = GPU_TRIALS[mode]
    path = gpu / name
    frequencies = set(map(int, value(gpu / 'available_frequencies').split()))
    if value(gpu / 'governor') != 'simple_ondemand':
        raise ValueError('Expected simple_ondemand')
    if min(frequencies) != 160000000 or int(value(gpu / 'max_freq')) < 525000000:
        raise ValueError('Check the GPU range and leave power-saver before testing')
    if name == 'min_freq' and target not in frequencies:
        raise ValueError(f'GPU frequency {target} unavailable')
    # min_freq shows the effective QoS floor, including transient GPU boosts.
    # Never capture a boost as the value to restore.
    wait_value(gpu / 'min_freq', min(frequencies))
    interval = int(value(gpu / 'polling_interval'))
    if interval != 50:
        raise ValueError(f'Expected stock 50 ms polling, got {interval} ms')
    before = interval if name == 'polling_interval' else min(frequencies)
    try:
        path.write_text(f'{target}\n')
        wait_value(path, target)
        print(f'{path}: {before} -> {target} {unit} confirmed', file=sys.stderr, flush=True)
        yield
    finally:
        failure = sys.exc_info()[1]
        try:
            if name == 'polling_interval' and int(value(path)) not in (target, before):
                raise RuntimeError('Polling interval changed externally, left untouched')
            # Even a temporary thermal cap or boost can hide our min_freq
            # request. Always release it before verifying the effective floor.
            path.write_text(f'{before}\n')
            print(f'Requested {name}={before} {unit}, checking...', file=sys.stderr)
            wait_value(path, before)
        except (ValueError, OSError, RuntimeError) as exc:
            cause = f'Trial stopped: {failure!r}. ' if failure else ''
            raise RuntimeError(f'{cause}Could not confirm {path}={before}: {exc}') from exc
        print(f'GPU {name} restored: {before} {unit}', file=sys.stderr)


def sample(cpu, gpu, temp, seconds):
    warned = set()

    def reading(path):
        try:
            return int(value(path))
        except (OSError, ValueError) as exc:
            if path not in warned:
                print(f'Missing sample at {path}: {exc}. Leaving blank.', file=sys.stderr)
                warned.add(path)
            return None

    writer = csv.writer(sys.stdout)
    writer.writerow(['elapsed_s', 'policy0_khz', 'policy6_khz', 'gpu_hz', 'gpuss0_mC'])
    print(f'Trial started: {seconds}s (Ctrl+C to stop)', file=sys.stderr, flush=True)
    start = time.monotonic()
    report = 30
    while (elapsed := time.monotonic() - start) < seconds:
        if elapsed >= report:
            print(f'{seconds - report}s remaining', file=sys.stderr, flush=True)
            report += 30
        clocks = [reading(cpu / p / 'scaling_cur_freq') for p in FLOORS]
        writer.writerow([round(elapsed, 3), *clocks, reading(gpu / 'cur_freq'), reading(temp)])
        sys.stdout.flush()
        time.sleep(0.1)
    print(f'Trial completed: {elapsed:.1f}s', file=sys.stderr)


def stop(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('baseline', 'cpu-balanced', *GPU_TRIALS))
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
        parser.error(f'{args.mode} needs root')
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    with open('/run/erhai-gpu-trial.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        trial = cpu_trial(cpu) if args.mode == 'cpu-balanced' else gpu_trial(gpu, args.mode)
        with trial:
            sample(cpu, gpu, temp, args.seconds)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(str(error))
