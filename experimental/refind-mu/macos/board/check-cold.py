#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run only the emitted cold-entry fallback in a synthetic ARM64 machine."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import tempfile

S = r'''
.section .text.boot,"ax"
.global _start
_start:
    mov x0,#0x1122
    mov x1,#0x3344
    mov x2,#0x5566
    mov x3,#0x7788
    ldr x10, =0x413aa000
    mov sp,x10
    msr daifclr,#15
    b _cold
.section .fallback,"ax"
fallback:
    mov x9,#0x1122
    cmp x0,x9
    b.ne fail
    mov x9,#0x3344
    cmp x1,x9
    b.ne fail
    mov x9,#0x5566
    cmp x2,x9
    b.ne fail
    mov x9,#0x7788
    cmp x3,x9
    b.ne fail
    ldr x9,=0x413aa000
    cmp sp,x9
    b.ne fail
    mrs x9,daif
    cbnz x9,fail
    adr x1,ok
    b show
fail:
    adr x1,bad
show:
    mov x0,#4
    hlt #0xf000
    ldr x1,=0x20026
    mov x0,#0x18
    hlt #0xf000
1:  b 1b
ok: .asciz "ROUTE A: original fallback x0..x3/SP/DAIF preserved\n"
bad: .asciz "ROUTE A: fallback ABI error\n"
.section .cold,"ax"
_cold:
.incbin "entry.bin"
'''


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fixture",type=Path)
    ap.add_argument("--qemu-data",type=Path)
    x=ap.parse_args()
    manifest=json.loads((x.fixture/"candidate.json").read_text())
    if manifest["hardware_gate"] or manifest["route_a"]["status"]!="fixture; no hardware functionality":
        raise ValueError("only a verified local fixture build may run in this test")
    img=x.fixture/"boot-a-NOT-FOR-DEVICE.img"
    off=manifest["layout"]["original_limit"]
    with img.open("rb") as image, tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        b=image.read(4096)
        if b[:8]!=b"ANDROID!" or struct.unpack_from("<I",b,40)[0]!=4: raise ValueError("not v4")
        head=image.read(64)
        if len(head)!=64 or head[56:60]!=b"ARMd" or struct.unpack_from("<I",head)[0]!=(0x14000000|off//4):
            raise ValueError("expected the raw non-deployable fixture Image")
        image.seek(4096+off)
        cold=image.read(65536)
        (work/"entry.bin").write_bytes(cold)
        (work/"harness.S").write_text(S)
        (work/"harness.ld").write_text(
            "ENTRY(_start)\nSECTIONS {\n .text 0x40080000 : { *(.text.boot) }\n"
            " .fallback 0x41000040 : { *(.fallback) }\n"
            f" .cold {0x41000000+off:#x} : {{ *(.cold) }}\n"
            " /DISCARD/ : { *(.note*) *(.comment) }\n}\n")
        subprocess.run(["clang","--target=aarch64-none-elf","-c","harness.S","-o","harness.o"],cwd=work,check=True)
        subprocess.run(["ld.lld","-T","harness.ld","harness.o","-o","harness.elf"],cwd=work,check=True)
        args=["qemu-system-aarch64","-machine","virt,accel=tcg","-cpu","max","-m","256",
              "-nographic","-monitor","none","-nic","none","-semihosting","-kernel","harness.elf"]
        if x.qemu_data: args += ["-L",str(x.qemu_data.resolve())]
        run=subprocess.run(args,cwd=work,capture_output=True,timeout=20,text=True)
        text=run.stdout+run.stderr
        if "original fallback x0..x3/SP/DAIF preserved" not in text or "ABI error" in text:
            raise RuntimeError(text)
        print("Cold-entry fixture: original fallback x0..x3/SP/DAIF preserved")


if __name__=="__main__":
    main()
