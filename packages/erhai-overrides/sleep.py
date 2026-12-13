#!/usr/bin/python3
"""Select the Erhai s2idle test policy without restarting logind."""
import argparse
import fcntl
import os
from pathlib import Path
import sys

ETC = Path("/etc/systemd")
LIB = Path("/usr/lib/erhai")
POWER = Path("/sys/power")
SLEEP = "sleep.conf.d/90-erhai.conf"
LID = "logind.conf.d/90-erhai.conf"
FILES = {SLEEP: "sleep.conf", LID: "lid.conf"}
PROFILES = {"disable": (), "manual": (SLEEP,), "enable": (SLEEP, LID)}


def target_for(name):
    return Path(os.path.relpath(LIB / FILES[name], (ETC / name).parent))


def selected():
    active = []
    for name in FILES:
        link = ETC / name
        if link.is_symlink() and link.readlink() == target_for(name):
            active.append(name)
        elif link.exists() or link.is_symlink():
            raise ValueError(f"unmanaged file at {link}, leaving it untouched")
    return tuple(active)


def configure(profile):
    before = selected()
    wanted = PROFILES[profile]
    if wanted:
        if ("mem" not in (POWER / "state").read_text().split()
                or "s2idle" not in (POWER / "mem_sleep").read_text().replace(
                    "[", "").replace("]", "").split()):
            raise ValueError("kernel does not advertise s2idle via mem")
        for name in wanted:
            if not (LIB / FILES[name]).is_file():
                raise ValueError(f"missing template {FILES[name]}")
    changed = []
    try:
        # Enable suspend before lid handling. Disable lid handling first.
        for name in (SLEEP, LID) if profile == "enable" else (LID, SLEEP):
            path = ETC / name
            if name in wanted and name not in before:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(target_for(name))
                changed.append(name)
            elif name in before and name not in wanted:
                path.unlink()
                changed.append(name)
    except OSError:
        for name in reversed(changed):
            if name in before:
                (ETC / name).symlink_to(target_for(name))
            else:
                (ETC / name).unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", default="status", choices=["status", *PROFILES])
    action = parser.parse_args().action
    if action == "status":
        current = selected()
        print("Configured profile", next((k for k, v in PROFILES.items() if v == current),
                                         "incomplete"))
        for name in ("state", "mem_sleep"):
            path = POWER / name
            print(name, path.read_text().strip() if path.exists() else "unavailable")
        return
    if os.geteuid():
        parser.error("changing sleep policy requires root")
    with open("/run/erhai-sleep.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        configure(action)
    print("Policy saved. Reboot before testing lid behaviour.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"erhai-sleep: {exc}")
