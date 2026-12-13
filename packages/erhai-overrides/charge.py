#!/usr/bin/python3
"""Erhai charging policy for the Perpetua power_supply ABI."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import sys
import time

BAT = Path("/sys/class/power_supply/qcom-battmgr-bat")
USB = BAT.with_name("qcom-battmgr-usb")
PUMP = BAT.with_name("sc8547-svooc")
STATE = Path("/var/lib/erhai-charge")
MODES = {
    "auto": ("Fast", "auto"),
    "standard": ("Standard", "auto"),
    "pause": ("Standard", "inhibit-charge"),
    "plc": ("Fast", "inhibit-charge"),
}


def read(path):
    text = path.read_text().strip()
    selected = re.search(r"\[([^]]+)\]", text)
    return selected[1] if selected else text


def show():
    hybrid = (USB / "erhai_mode").exists()
    route = [("Requested mode", USB / "erhai_mode"), ("Contract", USB / "charge_contract")] if hybrid else [
        ("SuperVOOC online", PUMP / "online"), ("Pump policy", PUMP / "charge_types")]
    for label, path in [
        ("USB", USB / "usb_type"), ("USB online", USB / "online"),
        *route,
        ("Battery", BAT / "status"), ("Capacity (%)", BAT / "capacity"),
        ("Behaviour", BAT / "charge_behaviour"),
        ("End threshold (%)", BAT / "charge_control_end_threshold"),
    ]:
        try:
            print(label, read(path))
        except OSError:
            print(label, "unavailable")
    try:
        watts = int(read(BAT / "voltage_now")) * int(read(BAT / "current_now")) / 1e12
        print(f"Battery net {watts:+.2f} W")
    except (OSError, ValueError):
        print("Battery net unavailable")


def apply(mode=None, limit=None):
    changes = []
    if limit is not None:
        if not 20 <= int(limit) <= 100:
            raise ValueError("end threshold must be 20..100")
        changes.append((BAT / "charge_control_end_threshold", str(int(limit))))
    if mode is not None:
        if mode not in MODES:
            raise ValueError("unknown mode")
        if (USB / "erhai_mode").exists():
            # Candidate kernel arbitrates serial, UFCS and PPS under one lock.
            changes.append((USB / "erhai_mode", mode))
        else:
            pump, behaviour = MODES[mode]
            changes.extend([(PUMP / "charge_types", pump), (BAT / "charge_behaviour", behaviour)])
    # Snapshot before writing. Only the two documented charge policies are ours.
    old = {p: read(p) for p, _ in changes}
    if USB / "erhai_mode" in old and old[USB / "erhai_mode"] not in MODES:
        raise ValueError("unknown kernel policy")
    if PUMP / "charge_types" in old and (
            old[BAT / "charge_behaviour"] not in ("auto", "inhibit-charge")
            or old[PUMP / "charge_types"] not in ("Standard", "Fast")):
        raise ValueError("another charge policy is active")
    undo = []
    try:
        for path, value in changes:
            if old[path] != value:
                path.write_text(value + "\n")
                undo.append(path)
            if read(path) != value:
                raise OSError(f"{path.name} readback mismatch")
            if path == PUMP / "charge_types" and value == "Standard":
                # The driver's worker ends the session asynchronously.
                for _ in range(50):
                    if read(PUMP / "online") == "0":
                        break
                    time.sleep(0.1)
                else:
                    raise OSError("SuperVOOC still online")
    except OSError:
        for path in reversed(undo):
            try:
                path.write_text(old[path] + "\n")
            except OSError as exc:
                print(f"Rollback failed: {exc}", file=sys.stderr)
        raise


def update(action, limit=None):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == "restore":
            def saved(key):
                path = STATE / key
                return read(path) if path.exists() else None
            apply(saved("mode"), saved("limit"))
            return
        key = "limit" if action == "limit" else "mode"
        value = str(limit) if key == "limit" else action
        target = STATE / key
        temp = STATE / "pending"
        temp.write_text(value + "\n")
        apply(None if key == "limit" else action, limit)
        if value in ("auto", "100"):
            target.unlink(missing_ok=True)
            temp.unlink()
        else:
            temp.replace(target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", nargs="?", default="status",
                        choices=["status", "restore", "limit", *MODES])
    parser.add_argument("percent", nargs="?", type=int)
    args = parser.parse_args()
    if (args.action == "limit") != (args.percent is not None):
        parser.error("only limit requires a percentage")
    if args.action == "status":
        show()
        return
    if os.geteuid():
        parser.error("policy changes require root")
    try:
        update(args.action, args.percent)
    except (OSError, ValueError) as exc:
        sys.exit(f"erhai-charge: {exc}")


if __name__ == "__main__":
    main()
