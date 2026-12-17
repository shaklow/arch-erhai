#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
set -euo pipefail
[[ $# == 5 ]] || { echo "Usage: compile.sh UPSTREAM MU WORK cold|request SRC" >&2; exit 2; }
u=$1 mu=$2 w=$3 mode=$4 src=$5
d=$src/board
cd "$w"
f=(-I"$w" -I"$src" -I"$d" -I"$u/boot/stage0" -I"$u/firmware/boot-manager")
if [[ $mode == cold ]]; then
    c=(clang --target=aarch64-none-elf -O2 -ffreestanding -fno-builtin -fno-stack-protector
       -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-jump-tables -fno-zero-initialized-in-bss
       -fno-pic -mstrict-align -mgeneral-regs-only -mcmodel=tiny -Wall -Wextra -Werror -Wno-unused-function
       "${f[@]}")
    "${c[@]}" -c "$d/ColdEntry.S" -o entry.o
    "${c[@]}" -c "$d/ColdRouter.c" -o router.o
    "${c[@]}" -c "$src/MacPolicy.c" -o policy.elf.o
    ld.lld -static --no-pie --no-undefined -T "$d/cold.ld" entry.o router.o policy.elf.o -o cold.elf
    test -z "$(llvm-nm --undefined-only cold.elf)"
    llvm-objcopy -O binary -j .text cold.elf cold.bin
elif [[ $mode == request ]]; then
    f+=(-I"$mu/MdePkg/Include" -I"$mu/MdePkg/Include/AArch64")
    c=(clang --target=aarch64-pc-windows-msvc -O2 -ffreestanding -fshort-wchar -fno-builtin -fno-stack-protector
       -Wall -Wextra -Werror "${f[@]}")
    "${c[@]}" -c "$d/BoardRequest.c" -o board.obj
    "${c[@]}" -c "$src/Request.c" -DEfiMain=RequestApp -o app.obj
    "${c[@]}" -c "$src/Provider.c" -o provider.obj
    "${c[@]}" -c "$src/MacPolicy.c" -o policy.obj
    lld-link /machine:arm64 /subsystem:efi_application /nodefaultlib /entry:EfiMain /timestamp:0 /filealign:4096 \
      board.obj app.obj provider.obj policy.obj /out:request.efi
else
    exit 2
fi
