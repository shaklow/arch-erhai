#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the test-only EFI program with and without an emulated provider."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import time


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


def qmp(p, name, **kwargs):
    p.stdin.write((json.dumps(dict(execute=name, arguments=kwargs)) + "\n").encode())
    p.stdin.flush()
    while line := p.stdout.readline():
        item = json.loads(line)
        if "error" in item:
            raise RuntimeError(str(item["error"]))
        if "return" in item:
            return item["return"]
    raise RuntimeError("QMP stopped")


def wait_text(p, serial, text):
    for _ in range(240):
        if serial.exists() and text in serial.read_bytes():
            return
        if p.poll() is not None:
            break
        time.sleep(0.25)
    raise RuntimeError(f"missing expected line {text!r} in {serial}")


def boot(src, dst, *, code, vars_template, qemu_data=None, key=None,
         expect=b"no verified Route A handoff", not_expect=b"ROUTE A FIXTURE ERROR"):
    dst.mkdir()
    var = dst / "vars.fd"
    shutil.copyfile(vars_template, var)
    serial = dst / "serial.txt"
    esp = dst / "test-esp.img"
    with esp.open("xb") as handle:
        handle.truncate(80 * 1024**2)
    run("mkfs.fat", "-F", "32", "-n", "QEMU_TEST", esp)
    run("mmd", "-i", esp, "::/EFI", "::/EFI/BOOT")
    run("mcopy", "-i", esp, src, "::/EFI/BOOT/bootaa64.efi")
    opts = ["qemu-system-aarch64", "-machine", "virt,accel=tcg", "-cpu", "max", "-m", "768",
            "-nic", "none", "-display", "none", "-monitor", "none", "-qmp", "stdio", "-no-reboot",
            "-serial", f"file:{serial}", "-device", "qemu-xhci", "-device", "usb-kbd",
            "-drive", f"if=pflash,format=raw,readonly=on,file={code}",
            "-drive", f"if=pflash,format=raw,file={var}",
            "-drive", f"if=none,format=raw,file={esp},id=esp,snapshot=on",
            "-device", "virtio-blk-pci,drive=esp"]
    if qemu_data:
        opts += ["-L", qemu_data]
    with (dst / "stderr.txt").open("wb") as error, subprocess.Popen(
            opts, stderr=error, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            if not proc.stdout.readline():
                raise RuntimeError("QMP initialization failed")
            qmp(proc, "qmp_capabilities")
            if key:
                wait_text(proc, serial, b"Press M to confirm")
                qmp(proc, "human-monitor-command", **{"command-line": "sendkey " + key})
            wait_text(proc, serial, expect)
            if not_expect in serial.read_bytes():
                raise RuntimeError(f"unexpected marker {not_expect!r}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
    print(expect.decode())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build", type=Path)
    p.add_argument("fresh_output", type=Path)
    p.add_argument("--code", required=True, type=Path)
    p.add_argument("--vars", required=True, type=Path)
    p.add_argument("--qemu-data", type=Path)
    x = p.parse_args()
    d = x.fresh_output.resolve()
    d.mkdir()
    args = dict(code=x.code.resolve(), vars_template=x.vars.resolve(), qemu_data=x.qemu_data)
    boot(x.build.resolve() / "Request.NOT-FOR-DEVICE.efi", d / "no-provider", **args)
    fixture = x.build.resolve() / "ProviderFixture.NOT-FOR-DEVICE.efi"
    boot(fixture, d / "cancel", **args, key="esc", expect=b"CANCELLED WITHOUT WRITES")
    boot(fixture, d / "confirm", **args, key="m", expect=b"REQUEST CONSUMED EXACTLY ONCE")


if __name__ == "__main__":
    main()
