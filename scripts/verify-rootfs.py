#!/usr/bin/env python3
"""Inspect an Erhai root filesystem archive without extracting it."""

import argparse
from pathlib import Path, PurePosixPath
from posixpath import normpath
import subprocess
import tarfile


def verify(archive, profile="minimal"):
    required = {
        "./usr/bin/pacman", "./usr/bin/systemctl", "./usr/bin/sudo",
        "./usr/bin/NetworkManager", "./usr/bin/sshd", "./etc/shadow",
        "./etc/machine-id", "./etc/pacman.d/mirrorlist",
    }
    links = {"./etc/systemd/system/multi-user.target.wants/NetworkManager.service": "NetworkManager.service"}
    arm64_binaries = {"./usr/bin/pacman"}
    config_lines = {}
    masks = set()
    if profile == "phonewave":
        profile_dir = Path(__file__).resolve().parents[1] / "profiles/phonewave"
        masks = {"./etc/systemd/system/" + unit for unit in
                 (profile_dir / "masks").read_text().splitlines()}
        required.update(masks)
        links["./etc/systemd/system/multi-user.target.wants/denial.service"] = "denial.service"
        links["./usr/lib/systemd/system/multi-user.target.wants/erhai-charge.service"] = "erhai-charge.service"
        links["./usr/lib/systemd/system/multi-user.target.wants/tuned-ppd.service"] = "tuned-ppd.service"
        config_lines.update({
            "./usr/share/erhai/ppd.conf": b"default=balanced",
            "./usr/lib/tuned/recommend.d/20-erhai.conf": b"[erhai-balanced]",
            "./usr/lib/systemd/system/tuned-ppd.service.d/60-erhai.conf":
                b"BindReadOnlyPaths=/usr/share/erhai/ppd.conf:/etc/tuned/ppd.conf",
        })
        required.update({"./usr/lib/systemd/system/tuned.service", "./usr/lib/systemd/system/tuned-ppd.service"})
        required.update(f"./usr/lib/tuned/profiles/erhai-{mode}/tuned.conf"
                        for mode in ("power-saver", "balanced", "performance"))
        arm64_binaries.update({"./usr/bin/deniald", "./usr/bin/steinerd", "./usr/bin/hexagonrpcd"})
        arm64_binaries.update({"./usr/bin/" + binary for binary in
                               ("ffmpeg", "ffprobe", "mpv", "gst-inspect-1.0", "gst-launch-1.0")})
        required.update({"./usr/lib/gstreamer-1.0/libgstvideo4linux2.so",
                         "./usr/lib/gstreamer-1.0/libgstvideoparsersbad.so"})
        config_lines.update({
            "./etc/systemd/system/denial.service.d/user.conf": b"User=denial-setup",
            "./etc/pacman.conf": b"Include = /etc/pacman.d/myarchrepo.conf",
            "./etc/pacman.d/denial.conf": b"[denial-phone]",
            "./usr/share/erhai/phone.conf": b"sensors=adsp",
            "./usr/lib/systemd/system-generators/erhai-phonewave": b'exec /usr/lib/systemd/system-generators/phonewave-tail --tail /usr/share/erhai "$@"',
            "./usr/lib/systemd/system/hexagonrpcd-stock-sensors@adsp.service.d/60-erhai.conf":
                b"ExecStart=/usr/bin/python /usr/lib/erhai/stock-sensors.py --dsp adsp /run/hexagonrpcd",
            "./usr/share/erhai/steinerd/top": b"+x",
            "./usr/bin/erhai-sleep": b"#!/usr/bin/python3",
            "./usr/lib/erhai/sleep.conf": b"MemorySleepMode=s2idle",
            "./usr/lib/erhai/lid.conf": b"HandleLidSwitch=suspend",
            "./usr/bin/erhai-charge": b"#!/usr/bin/python3",
            "./usr/lib/systemd/system/erhai-charge.service": b"ExecStart=/usr/bin/python3 /usr/bin/erhai-charge restore",
        })
        required.update({"./usr/lib/phonewave-system/first-user", "./usr/share/erhai/myarchrepo.asc",
                         "./usr/lib/firmware/qcom/sm8750/OnePlus-Pad-2-Pro-tplg.bin"})
    if profile == "denial":
        links.update({
            "./etc/systemd/system/default.target": "graphical.target",
            "./etc/systemd/system/display-manager.service": "sddm.service",
        })
        arm64_binaries.update({"./usr/bin/deniald", "./usr/bin/sddm"})
        config_lines.update({
            "./etc/denial/session.conf": b"DENIAL_SHELL_PROFILE=mobile",
            "./usr/share/wayland-sessions/denial.desktop": b"Exec=/usr/bin/denial-session",
            "./usr/lib/sddm/sddm.conf.d/erhai.conf": b"InputMethod=qtvirtualkeyboard",
        })
        required.update({
            "./usr/bin/denial-session", "./etc/denial/outputs.conf",
            "./usr/lib/denial/flutter/lib/libapp.so", "./usr/lib/denial/flutter/lib/libflutter_engine.so",
            "./usr/lib/qt6/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.so",
        })
    required.update(links, arm64_binaries, config_lines)
    found = set()
    with subprocess.Popen(["zstd", "-dc", "--", archive], stdout=subprocess.PIPE) as decoder:
        with tarfile.open(fileobj=decoder.stdout, mode="r|") as tar:
            for member in tar:
                name = member.name
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or member.isdev():
                    raise ValueError(f"invalid archive entry {name}")
                if name == "./etc/pacman.d/gnupg" or name.startswith("./etc/ssh/ssh_host_"):
                    raise ValueError(f"unexpected generated key material {name}")
                if str(path) in {
                    "usr/lib/erhai/series/linux-erhai-testing", "usr/lib/erhai/series/linux-erhai-lts",
                    "usr/bin/erhai-power", "usr/bin/erhai-video",
                }:
                    raise ValueError(f"unexpected optional package in base image: {name}")
                if profile == "phonewave" and name in {
                    "./usr/bin/slot-success", "./usr/lib/slot-success/qbootctl",
                    "./etc/systemd/sleep.conf.d/90-erhai.conf",
                    "./etc/systemd/logind.conf.d/90-erhai.conf",
                    "./etc/systemd/system/display-manager.service",
                }:
                    raise ValueError(f"unexpected Phonewave entry {name}")
                if name not in required:
                    continue
                if name in found:
                    raise ValueError(f"duplicate archive entry {name}")
                found.add(name)
                if name in masks:
                    if not member.issym() or member.linkname != "/dev/null":
                        raise ValueError(f"unmasked unit {name}")
                    continue
                if name in links:
                    destination = normpath(PurePosixPath("/") / path.parent / member.linkname)
                    if not member.issym() or destination != f"/usr/lib/systemd/system/{links[name]}":
                        raise ValueError(f"invalid systemd link {name}")
                    continue
                if not member.isfile() or member.uid != 0:
                    raise ValueError(f"invalid type or owner for {name}")
                if name in arm64_binaries:
                    elf = tar.extractfile(member).read(20)
                    if elf[:6] != b"\x7fELF\x02\x01" or elf[18:20] != b"\xb7\x00":
                        raise ValueError(f"{name} is missing a little-endian AArch64 ELF header")
                if name in config_lines and config_lines[name] not in tar.extractfile(member).read().splitlines():
                    raise ValueError(f"missing expected setting in {name}")
                if name in {"./usr/bin/erhai-charge", "./usr/bin/erhai-sleep"} and not member.mode & 0o111:
                    raise ValueError(f"{name} is not executable")
                if name == "./usr/bin/sudo" and not member.mode & 0o4000:
                    raise ValueError("sudo is missing its setuid bit")
                if name == "./etc/shadow":
                    root = next(
                        line.split(b":")[1] for line in tar.extractfile(member) if line.startswith(b"root:")
                    )
                    if not root.startswith((b"!", b"*")):
                        raise ValueError("root account has an enabled password")
                if name == "./etc/machine-id" and member.size:
                    raise ValueError("archive contains a machine ID")
        # The tar reader stops at the end-of-archive marker. Drain padding so
        # zstd still validates the complete compressed stream.
        while decoder.stdout.read(65536):
            pass
        if decoder.wait():
            raise ValueError("zstd could not validate the archive")
    if missing := required - found:
        raise ValueError("missing archive entries: " + ", ".join(sorted(missing)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--profile", choices=("minimal", "denial", "phonewave"), default="minimal")
    args = parser.parse_args()
    try:
        verify(args.archive, args.profile)
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Verified {args.profile} AArch64 root filesystem: {args.archive}")
