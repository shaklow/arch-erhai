#!/usr/bin/env bash
# Apply the exact boot manager patch with upstream flags and check ARM64 objects.
set -euo pipefail
patched=$(realpath "$1")
work=$2
manager=$patched/firmware/boot-manager
mkdir "$work"
cd "$work"
python3 -m unittest discover -s "$manager/tests" -p test_menu_watchdog.py
for name in unixnu mu; do
    if [[ $name == unixnu ]]; then
        url=https://github.com/UniXNU/UniXNU.git
        commit=47657585ad2b357de7d544e7bd94057d0cef6c13
    else
        url=https://github.com/microsoft/mu_basecore.git
        commit=cfb93724a06ff86ff5ba971413368a7809ee42a5
    fi
    git init -q "$name"
    git -C "$name" fetch --depth=1 "$url" "$commit"
    git -C "$name" checkout -q --detach "$commit"
done
cd unixnu
patch --batch --forward --fuzz=0 -s -p1 < "$manager/unixnu-boot-manager.patch"
d=package/UniXNUPkg/Library/UniXNULib
cp "$manager"/{BootHandoff.h,PickerLogic.h,UiPicker.c,generated/PickerAssets.h} "$d"
cp "$manager"/{ErhaiGuardStore.h,ErhaiSdam.h,ErhaiBootTerminal.h,LinuxFdtTransplant.h,ErhaiBootBridge.c,ErhaiTouch.c,NoTouch.c} "$d"
cp "$patched/drivers/common/touch"/{TouchSpiTiming.h,TouchSpiTlmm.h} "$d"
cp "$patched/drivers/board/erhai/touch/Nt36536Protocol.h" "$d"
printf 'STATIC CONST UINT8 mTouchFirmware[258048] = {0};\n' > "$d/TouchFirmware.h"
cp "$patched/boot/stage0/handoff.h" "$d/stage0_handoff.h"
cp "$patched/boot/guard/boot_guard.h" "$d/boot_guard.h"
cp "$patched/boot/darwin/Handoff.h" "$d/Handoff.h"
cp "$patched/firmware/diagnostic/Checkpoint.h" "$d/Checkpoint.h"
python3 - "$patched" "$d/ErhaiBootBoard.h" <<'PY'
from pathlib import Path
import runpy, sys, tomllib
patched, out = Path(sys.argv[1]), Path(sys.argv[2])
mod = runpy.run_path(str(patched / "tools/boot-stage-darwin.py"))
cfg = tomllib.loads((patched / "boards/erhai/board.toml").read_text())
out.write_text(mod["render_boot_board_header"](cfg))
PY
arm_inc=../mu/ArmPkg/Include
if [[ ! -f "$arm_inc/Library/ArmSmcLib.h" ]]; then
    arm_inc=../stub-inc
    mkdir -p "$arm_inc/Library"
    cat > "$arm_inc/Library/ArmSmcLib.h" <<'EOF'
#ifndef ARM_SMC_LIB_H_
#define ARM_SMC_LIB_H_
typedef struct { UINTN Arg0, Arg1, Arg2, Arg3, Arg4, Arg5, Arg6, Arg7; } ARM_SMC_ARGS;
VOID ArmCallSmc (IN OUT ARM_SMC_ARGS *Args);
#endif
EOF
fi
# The full board build generates this logging PCD and links the EFI protocols.
clang --target=aarch64-none-elf -ffreestanding -fshort-wchar -Werror \
    -D_PCD_GET_MODE_32_PcdUniXNUDebugLevel=0 -I../mu/MdePkg/Include \
    -I../mu/MdePkg/Include/AArch64 -I../mu/MdeModulePkg/Include \
    -I"$arm_inc" -Ipackage/UniXNUPkg/Include -I"$d" \
    -c "$d"/{Main,Volume,Menu,UiPicker,ErhaiBootBridge,ErhaiTouch,NoTouch}.c
