#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Clear UniXNU boot guard attempts once generic userspace health checks hold."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time


DEFAULT_CONFIG = Path("/etc/erhai/boot-healthy.conf")
DEFAULT_BOOT_SWITCH = "/usr/bin/boot-switch"
DEFAULT_SETTLE = 15
DEFAULT_WAIT = 30
MAX_SECONDS = 600
DEFAULT_ANY_UNITS = (
    "sshd.service",
    "denial.service",
    "umbriel-session.service",
    "display-manager.service",
    "getty@tty1.service",
)
BLOCKED_TARGETS = ("emergency.target", "rescue.target")


def parse_unit_list(raw):
    items = []
    for token in raw.replace(",", " ").split():
        if token and token not in items:
            items.append(token)
    return tuple(items)


def load_config(path):
    cfg = {
        "units": (),
        "any_units": DEFAULT_ANY_UNITS,
        "settle": DEFAULT_SETTLE,
        "wait": DEFAULT_WAIT,
    }
    if not path or not path.exists():
        return cfg
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.split("#", 1)[0].strip()
        if not stripped:
            continue
        if "=" not in stripped:
            raise ValueError(f"{path}:{lineno}: expected key=value")
        key, value = (part.strip() for part in stripped.split("=", 1))
        if key in ("units", "any_units"):
            cfg[key] = parse_unit_list(value)
        elif key in ("settle", "wait"):
            seconds = int(value)
            if seconds < 0 or seconds > MAX_SECONDS:
                raise ValueError(f"{path}:{lineno}: {key} must be between 0 and {MAX_SECONDS}")
            cfg[key] = seconds
        else:
            raise ValueError(f"{path}:{lineno}: unknown key {key!r}")
    if not cfg["units"] and not cfg["any_units"]:
        raise ValueError(f"{path}: configure at least one unit in units or any_units")
    return cfg


def unit_state(unit):
    proc = subprocess.run(
        ["systemctl", "is-active", unit],
        capture_output=True,
        text=True,
        check=False,
    )
    return (proc.stdout or "").strip() or "unknown"


def root_is_writable(root="/"):
    return (os.statvfs(root).f_flag & os.ST_RDONLY) == 0


def evaluate_health(cfg, get_state=unit_state, is_rw=root_is_writable):
    if not is_rw():
        return False, (), "root filesystem is read-only"
    for target in BLOCKED_TARGETS:
        state = get_state(target)
        if state in ("active", "activating"):
            return False, (), f"{target} is {state}"
    sessions = get_state("systemd-user-sessions.service")
    if sessions != "active":
        return False, (), f"systemd-user-sessions.service is {sessions}"
    if cfg["units"]:
        missing = []
        active = []
        for unit in cfg["units"]:
            state = get_state(unit)
            if state == "active":
                active.append(unit)
            else:
                missing.append(f"{unit}={state}")
        if missing:
            return False, (), "required units not active: " + ", ".join(missing)
        return True, tuple(active), "ok"
    active = tuple(unit for unit in cfg["any_units"] if get_state(unit) == "active")
    if not active:
        return False, (), "no login/access service active among: " + ", ".join(cfg["any_units"])
    return True, active, "ok"


def run_health_check(
    cfg,
    boot_switch=DEFAULT_BOOT_SWITCH,
    get_state=unit_state,
    is_rw=root_is_writable,
    sleep=time.sleep,
    monotonic=time.monotonic,
    run_clear=None,
):
    deadline = monotonic() + cfg["wait"]
    ok, active, reason = evaluate_health(cfg, get_state=get_state, is_rw=is_rw)
    while not ok and monotonic() < deadline:
        remaining = deadline - monotonic()
        sleep(min(1.0, max(0.0, remaining)))
        ok, active, reason = evaluate_health(cfg, get_state=get_state, is_rw=is_rw)
    if not ok:
        raise RuntimeError(f"boot health check failed before settle: {reason}")
    if cfg["settle"] > 0:
        sleep(cfg["settle"])
        ok, active, reason = evaluate_health(cfg, get_state=get_state, is_rw=is_rw)
        if not ok:
            raise RuntimeError(f"boot health check failed after settle: {reason}")
    if run_clear is None:
        subprocess.run([boot_switch, "clear-attempts"], check=True)
    else:
        run_clear(boot_switch)
    return active


def main(argv=None):
    parser = argparse.ArgumentParser(description="Clear UniXNU boot guard after health checks.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--boot-switch", default=DEFAULT_BOOT_SWITCH)
    parser.add_argument("--root", default="/")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        active = run_health_check(
            cfg,
            boot_switch=args.boot_switch,
            is_rw=lambda: root_is_writable(args.root),
        )
    except Exception as exc:
        print(f"erhai-boot-healthy: {exc}", file=sys.stderr)
        return 1
    print(f"erhai-boot-healthy: confirmed via {', '.join(active)}; cleared boot guard attempts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
