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
cp "$patched/boot/stage0/handoff.h" "$d/stage0_handoff.h"
cp "$patched/boot/guard/boot_guard.h" "$d/boot_guard.h"
# The full board build generates this logging PCD and links the EFI protocols.
clang --target=aarch64-none-elf -ffreestanding -fshort-wchar -Werror \
    -D_PCD_GET_MODE_32_PcdUniXNUDebugLevel=0 -I../mu/MdePkg/Include \
    -I../mu/MdePkg/Include/AArch64 -I../mu/MdeModulePkg/Include \
    -Ipackage/UniXNUPkg/Include -I"$d" -c "$d"/{Main,Volume,Menu,UiPicker}.c
