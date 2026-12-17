#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
set -euo pipefail
[[ $# == 3 ]] || { echo "Usage: $0 PINNED_MAC_SOURCE PINNED_MU_HEADERS NEW_TEST_DIRECTORY" >&2; exit 2; }
base=$(realpath "$1")
mu=$(realpath "$2")
d=$(cd "$(dirname "$0")" && pwd)
project=$(realpath "$d/../../..")
w=$(realpath -m "$3")
[[ "$w/" != "$project/"* && "$w/" != "$base/"* && "$w/" != "$mu/"* ]]
test "$(git -C "$mu" rev-parse HEAD)" = cfb93724a06ff86ff5ba971413368a7809ee42a5
test -z "$(git -C "$mu" status --porcelain -- MdePkg/Include)"
mkdir -- "$w"
cd "$w"
ret=0
python3 -B "$d/preflight.py" --upstream "$base" || ret=$?
test "$ret" = 3
gcc -std=c11 -Wall -Wextra -Werror "$base/tests/boot/test_stage0.c" -o stage0-tests
./stage0-tests
make -s -C "$base/boot/stage0" OUT="$w/pinned-stage0" CC=clang
api=(-I"$base/firmware/boot-manager" -I"$base/boot/stage0" -I"$d")
gcc -std=c11 -Wall -Wextra -Werror "${api[@]}" "$d"/{MacPolicy,test-policy}.c -o policy-tests
./policy-tests
clang --target=aarch64-none-elf -std=c11 -Werror -ffreestanding -fno-builtin \
    -fno-stack-protector -fno-pic -fno-jump-tables -mstrict-align -mgeneral-regs-only \
    -O2 "${api[@]}" -c "$d/MacPolicy.c" -o router-seat-NOT-FOR-DEVICE.o
# Execute the same policy in an AArch64 ELF test process with mock PMIC I/O.
clang --target=aarch64-linux-gnu -ffreestanding -fno-builtin -fno-stack-protector \
    -std=c11 -Werror -Wall -Wextra -O2 "${api[@]}" -DNO_LIBC \
    -static -nostdlib -fuse-ld=lld -Wl,--entry=_start "$d"/{MacPolicy,test-policy}.c -o router-aarch64-tests
if command -v qemu-aarch64 >/dev/null; then
    qemu-aarch64 ./router-aarch64-tests
    echo 'AArch64 cold-route policy passed (simulated machine state)'
else
    echo 'AArch64 executor unavailable; compiled only'
fi
uefi=(-I"$mu/MdePkg/Include" -I"$mu/MdePkg/Include/AArch64")
coff() {
    clang --target=aarch64-pc-windows-msvc -std=c11 -ffreestanding -fshort-wchar \
        -fno-stack-protector -fno-builtin -Werror -Wall -Wextra -O2 "${api[@]}" "${uefi[@]}" -c "$@"
}
link() {
    lld-link /machine:arm64 /entry:EfiMain /subsystem:efi_application /nodefaultlib \
        /timestamp:0 /filealign:4096 "$@"
}
coff "$d/Request.c" -o Request.obj
link Request.obj /out:Request.NOT-FOR-DEVICE.efi
coff "$d/Request.c" -DEfiMain=RequestApp -o AppFixture.obj
for name in Provider MacPolicy Fixture; do
    coff "$d/$name.c" -o "$name.obj"
done
link Provider.obj MacPolicy.obj Fixture.obj AppFixture.obj /out:ProviderFixture.NOT-FOR-DEVICE.efi
llvm-readobj --file-headers ./*.efi | grep -E 'Machine:|Subsystem:'
ERHAI_MAC_TEST_UPSTREAM="$base" python3 -B -m unittest discover -s "$d" -p 'test_*.py'
echo 'Only local test components built. There is no combined boot image or device macOS menu.'
