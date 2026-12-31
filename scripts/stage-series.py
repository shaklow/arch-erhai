#!/usr/bin/env python3
"""Install the kernel menu overlay in a disposable pinned macOS checkout."""
from pathlib import Path
import os
import sys
import tomllib

root = Path(__file__).resolve().parents[1]
checkout = Path(sys.argv[1])
manager = checkout / "firmware/boot-manager"
pin = tomllib.loads((checkout / "pins/firmware.lock.toml").read_text())["unixnu"]
if pin["commit"] != "47657585ad2b357de7d544e7bd94057d0cef6c13":
    raise SystemExit("review kernel menu against the new UniXNU pin")
target = manager / "unixnu-boot-manager.patch"
patch = target.read_text()
if "ArchDiscover (" in patch:
    raise SystemExit("prepare a new checkout instead of reapplying the menu patch")
patch += (root / "patches/unixnu/series.patch").read_text()
for header in ("ErhaiSeries.h", "ErhaiSeriesMenu.h", "ErhaiSavedDefault.h"):
    lines = (root / "firmware" / header).read_text().splitlines()
    patch += f"--- /dev/null\n+++ b/package/UniXNUPkg/Library/UniXNULib/{header}\n"
    patch += f"@@ -0,0 +1,{len(lines)} @@\n"
    patch += "".join("+" + line + "\n" for line in lines)


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"review {label}")
    return text.replace(old, new)


logic = manager / "PickerLogic.h"
logic.write_text(replace_once(
    logic.read_text(),
    "#define PICKER_MAX_OS     4U",
    "#define PICKER_MAX_OS     5U",
    "OS limit for installer and Arch fallback",
))
picker = manager / "UiPicker.c"
picker.write_text(replace_once(
    picker.read_text(),
    "  mLang ^= 1U;",
    "  mLang ^= 1U;\n  Config->Lang = mLang;",
    "picker language handling",
))

bridge_path = manager / "ErhaiBootBridge.c"
bridge = bridge_path.read_text()
bridge = replace_once(
    bridge,
    '#include "ErhaiGuardStore.h"\n',
    '#include "ErhaiGuardStore.h"\n#include "ErhaiSavedDefault.h"\n',
    "ErhaiBootBridge includes",
)
bridge = replace_once(
    bridge,
    "STATIC BOOLEAN              mCountedCurrentEntry;\n",
    "STATIC BOOLEAN              mCountedCurrentEntry;\n"
    "STATIC erhai_saved_u8       mSkipSaveTarget;\n"
    "STATIC UINT8                mErhaiSavedSlot[ERHAI_SAVED_SLOT_BYTES];\n",
    "ErhaiBootBridge state fields",
)
saved_helpers = """STATIC EFI_STATUS
ErhaiSavedTransfer(EFI_BLOCK_IO_PROTOCOL *Block, unsigned Slot, BOOLEAN Write)
{
    EFI_LBA BlocksPerSlot = ERHAI_SAVED_SLOT_BYTES / Block->Media->BlockSize;
    EFI_LBA TotalSlots    = (Block->Media->LastBlock + 1) / BlocksPerSlot;
    EFI_LBA Lba           = (TotalSlots - ERHAI_SAVED_SLOTS + (EFI_LBA)Slot) * BlocksPerSlot;
    return Write ? Block->WriteBlocks(Block, Block->Media->MediaId, Lba, sizeof(mErhaiSavedSlot), mErhaiSavedSlot)
                 : Block->ReadBlocks(Block, Block->Media->MediaId, Lba, sizeof(mErhaiSavedSlot), mErhaiSavedSlot);
}

STATIC int
ErhaiSavedRead(VOID *Ctx, unsigned Slot, erhai_saved_u8 Record[ERHAI_SAVED_RECORD_BYTES])
{
    if (EFI_ERROR(ErhaiSavedTransfer(Ctx, Slot, FALSE))) {
        return -1;
    }
    CopyMem(Record, mErhaiSavedSlot, ERHAI_SAVED_RECORD_BYTES);
    return 0;
}

STATIC int
ErhaiSavedWrite(VOID *Ctx, unsigned Slot, CONST erhai_saved_u8 Record[ERHAI_SAVED_RECORD_BYTES])
{
    ZeroMem(mErhaiSavedSlot, sizeof(mErhaiSavedSlot));
    CopyMem(mErhaiSavedSlot, Record, ERHAI_SAVED_RECORD_BYTES);
    return EFI_ERROR(ErhaiSavedTransfer(Ctx, Slot, TRUE)) ? -1 : 0;
}

STATIC EFI_STATUS
ErhaiSavedInit(struct erhai_saved_io *Io)
{
    EFI_HANDLE *Handles = NULL;
    UINTN       Count   = 0;
    if (Io == NULL ||
        EFI_ERROR(gBS->LocateHandleBuffer(ByProtocol, &gEfiPartitionInfoProtocolGuid, NULL, &Count, &Handles))) {
        return EFI_NOT_FOUND;
    }
    EFI_BLOCK_IO_PROTOCOL *Found = NULL;
    for (UINTN i = 0; i < Count && Found == NULL; ++i) {
        EFI_PARTITION_INFO_PROTOCOL *Info  = NULL;
        EFI_BLOCK_IO_PROTOCOL       *Block = NULL;
        if (EFI_ERROR(gBS->HandleProtocol(Handles[i], &gEfiPartitionInfoProtocolGuid, (VOID **)&Info)) ||
            !ErhaiGuardIsPartition(Info) ||
            EFI_ERROR(gBS->HandleProtocol(Handles[i], &gEfiBlockIoProtocolGuid, (VOID **)&Block))) {
            continue;
        }
        UINT32 Bytes = Block->Media->BlockSize;
        if (!Block->Media->ReadOnly && Bytes != 0 && ERHAI_SAVED_SLOT_BYTES % Bytes == 0 &&
            Block->Media->LastBlock < MAX_UINT64) {
            EFI_LBA BlocksPerSlot = ERHAI_SAVED_SLOT_BYTES / Bytes;
            EFI_LBA TotalSlots    = (Block->Media->LastBlock + 1) / BlocksPerSlot;
            if (TotalSlots >= (EFI_LBA)(BOOT_GUARD_SLOTS + ERHAI_SAVED_SLOTS)) {
                Found = Block;
            }
        }
    }
    FreePool(Handles);
    if (Found == NULL) {
        return EFI_NOT_FOUND;
    }
    Io->read  = ErhaiSavedRead;
    Io->write = ErhaiSavedWrite;
    Io->ctx   = Found;
    return EFI_SUCCESS;
}

VOID ErhaiRememberBootSelection(CONST CHAR8 *EntryId)
{
    erhai_saved_u8 Target = erhai_saved_decide_write(&mSkipSaveTarget, EntryId);
    if (Target == ERHAI_SAVED_TARGET_NONE) {
        return;
    }
    struct erhai_saved_io Saved;
    if (EFI_ERROR(ErhaiSavedInit(&Saved))) {
        return;
    }
    if (erhai_saved_write(&Saved, Target) == 0) {
        CHAR8 Line[64];
        AsciiSPrint(Line, sizeof(Line), "Menu saved default -> %a\\n",
                    erhai_saved_name_from_id(Target));
        MenuCheckpoint(Line);
    }
}

VOID ErhaiApplyStage0Handoff(UNIXNU_CONFIG *Config)
"""
bridge = replace_once(
    bridge,
    "VOID ErhaiApplyStage0Handoff(UNIXNU_CONFIG *Config)\n",
    saved_helpers,
    "ErhaiBootBridge handoff entrypoint",
)
bridge = replace_once(
    bridge,
    "    mCountedCurrentEntry = FALSE;\n    mHandoffSeen         = FALSE;\n",
    "    mCountedCurrentEntry = FALSE;\n    mSkipSaveTarget      = ERHAI_SAVED_TARGET_NONE;\n    mHandoffSeen         = FALSE;\n",
    "ErhaiBootBridge handoff reset",
)
bridge = replace_once(
    bridge,
    """    struct boot_menu_decision Decision = boot_apply_handoff_policy_ex(
        Ids, (unsigned)Config->EntryCount, (unsigned)Config->DefaultIndex,
        (int)Config->Timeout, mHandoffSeen ? &Handoff : NULL, &mGuard, mHasMacosPrev ? 1 : 0);
    FreePool(Ids);

    Config->DefaultIndex = Decision.default_index;""",
    """    struct erhai_saved_io Saved;
    if (!EFI_ERROR(ErhaiSavedInit(&Saved))) {
        erhai_saved_u8 SavedTarget = erhai_saved_read(&Saved);
        Config->DefaultIndex = erhai_saved_apply_default(
            Ids, (unsigned)Config->EntryCount, (unsigned)Config->DefaultIndex, SavedTarget);
        if (SavedTarget != ERHAI_SAVED_TARGET_NONE) {
            CHAR8 Line[64];
            AsciiSPrint(Line, sizeof(Line), "Menu saved default=%a\\n",
                        erhai_saved_name_from_id(SavedTarget));
            MenuCheckpoint(Line);
        }
    }
    struct boot_menu_decision Decision = boot_apply_handoff_policy_ex(
        Ids, (unsigned)Config->EntryCount, (unsigned)Config->DefaultIndex,
        (int)Config->Timeout, mHandoffSeen ? &Handoff : NULL, &mGuard, mHasMacosPrev ? 1 : 0);
    FreePool(Ids);

    mSkipSaveTarget = erhai_saved_should_skip_oneshot(
        mHandoffSeen ? (erhai_saved_u32)Handoff.target : 0U,
        Decision.menu_countdown_sec);

    Config->DefaultIndex = Decision.default_index;""",
    "ErhaiBootBridge handoff decision",
)
bridge_path.write_text(bridge)


theme = sys.argv[2] if len(sys.argv) == 3 else os.environ.get("ERHAI_PICKER", "omokage")
if theme != "stock":
    import omokage
    archive = root / "firmware/omokage/grub-theme.zip" if theme == "omokage" else Path(theme)
    try:
        omokage.stage(manager, omokage.compile_theme(archive))
    except ModuleNotFoundError as exc:
        if exc.name != "PIL":
            raise
        raise SystemExit("Install Pillow for Omokage or use ERHAI_PICKER=stock") from exc
target.write_text(patch)
