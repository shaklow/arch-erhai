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
for header in ("ErhaiSeries.h", "ErhaiSeriesMenu.h", "ErhaiSavedDefault.h", "ErhaiTouchAsync.h"):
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
bridge = replace_once(
    bridge,
    "UINT32 ErhaiGetInstalledOs(VOID)\n",
    """UINT64 ErhaiMonotonicMs(VOID)
{
    diag_u64 Freq = frequency();
    if (Freq == 0) {
        return 0;
    }
    diag_u64 Now = counter();
    return (UINT64)((Now / Freq) * 1000U + ((Now % Freq) * 1000U) / Freq);
}

UINT32 ErhaiGetInstalledOs(VOID)
""",
    "ErhaiBootBridge monotonic clock",
)
bridge_path.write_text(bridge)

touch_path = manager / "ErhaiTouch.c"
touch = touch_path.read_text()
touch = replace_once(
    touch,
    '#include "Nt36536Protocol.h"\n',
    '#include "Nt36536Protocol.h"\n#include "ErhaiTouchAsync.h"\n',
    "ErhaiTouch includes",
)
touch = replace_once(
    touch,
    "STATIC struct touch_spi           mSpi;\n",
    "STATIC struct touch_spi           mSpi;\n"
    "STATIC struct erhai_touch_async   mAsync;\n"
    "STATIC diag_u64                   mInitStart;\n",
    "ErhaiTouch state fields",
)
touch = replace_once(
    touch,
    "    touch_spi_barrier(&mSpi);\n    mClaimed = FALSE;\n}\n",
    "    touch_spi_barrier(&mSpi);\n    mClaimed = FALSE;\n"
    "    if (!mTried) {\n        erhai_touch_async_reset(&mAsync);\n    }\n}\n",
    "ErhaiTouch release abort reset",
)
touch = replace_once(
    touch,
    """// Null, or the step that failed.
STATIC CONST CHAR8 *StartController(VOID)
{
    STATIC struct nt36536_reply Reply;
    struct nt36536_trim         Trim;
    struct touch_spi_levels     Levels = { 0, 0, 0 };

    mSpi.half_cycle_ticks = touch_spi_half_cycle_ticks(frequency(), ERHAI_TOUCH_SPI_MAX_HZ);
    ClaimPins();
    // When the panel was powered up is not known here.
    touch_sleep_ms(NT36536_SETTLE_MS);
    if (!nt36536_read_trim(&mSpi, &Trim, &Levels)) {
        return "trim";
    }
    CONST CHAR8 *Failed = nt36536_load(&mSpi, mTouchFirmware, &Reply);
    if (Failed != NULL) {
        return Failed;
    }
    mWide = nt36536_wide_contacts(Reply.bytes) != 0;
    if (EFI_ERROR(gBS->CreateEvent(EVT_NOTIFY_WAIT, TPL_CALLBACK, TouchWaitNotify, NULL, &mPointer.WaitForInput))) {
        return "event";
    }
    return NULL;
}

EFI_ABSOLUTE_POINTER_PROTOCOL *ErhaiEnsureTouchReady(UINTN *LoadMs)
{
    *LoadMs = 0;
    if (!mTried) {
        diag_u64     Start  = counter();
        CONST CHAR8 *Failed = StartController();
        mTried  = TRUE;
        mReady  = Failed == NULL;
        *LoadMs = (UINTN)((counter() - Start) * 1000U / frequency());
        CHAR8 Line[64];
        AsciiSPrint(Line, sizeof(Line), "Menu touch %a%a (%u ms)\\n", mReady ? "ready" : "failed: ", mReady ? "" : Failed,
                    (UINT32)*LoadMs);
        MenuCheckpoint(Line);
        if (!mReady) {
            ErhaiTouchRelease();
        }
    } else if (mReady && !mClaimed) {
        ClaimPins();
    }
    return mReady ? &mPointer : NULL;
}""",
    """STATIC uint64_t TouchNowMs(void)
{
    return (uint64_t)ErhaiMonotonicMs();
}

STATIC VOID FinishTouchInit(CONST CHAR8 *Failed)
{
    mTried = TRUE;
    mReady = Failed == NULL;
    diag_u64 Freq = frequency();
    UINT32   LoadMs = (Freq != 0) ? (UINT32)((counter() - mInitStart) * 1000U / Freq) : 0;
    CHAR8    Line[64];
    AsciiSPrint(Line, sizeof(Line), "Menu touch %a%a (%u ms)\\n", mReady ? "ready" : "failed: ", mReady ? "" : Failed,
                LoadMs);
    MenuCheckpoint(Line);
    if (!mReady) {
        ErhaiTouchRelease();
    }
}

ERHAI_TOUCH_STATUS ErhaiTouchStep(EFI_ABSOLUTE_POINTER_PROTOCOL **OutTouch)
{
    if (OutTouch != NULL) {
        *OutTouch = NULL;
    }
    if (mTried) {
        if (!mReady) {
            return ErhaiTouchFailed;
        }
        if (!mClaimed) {
            ClaimPins();
        }
        if (OutTouch != NULL) {
            *OutTouch = &mPointer;
        }
        return ErhaiTouchReady;
    }
    if (mAsync.phase == ERHAI_TOUCH_ASYNC_IDLE) {
        mInitStart            = counter();
        mSpi.half_cycle_ticks = touch_spi_half_cycle_ticks(frequency(), ERHAI_TOUCH_SPI_MAX_HZ);
        ClaimPins();
    }
    enum erhai_touch_async_rc Rc = erhai_touch_async_step(&mAsync, &mSpi, mTouchFirmware, TouchNowMs, 12U, 8U);
    if (Rc == ERHAI_TOUCH_ASYNC_BUSY) {
        return ErhaiTouchBusy;
    }
    if (Rc == ERHAI_TOUCH_ASYNC_ERR) {
        FinishTouchInit(mAsync.failed != NULL ? mAsync.failed : "unknown");
        return ErhaiTouchFailed;
    }
    mWide = nt36536_wide_contacts(mAsync.reply.bytes) != 0;
    if (mPointer.WaitForInput == NULL &&
        EFI_ERROR(gBS->CreateEvent(EVT_NOTIFY_WAIT, TPL_CALLBACK, TouchWaitNotify, NULL, &mPointer.WaitForInput))) {
        FinishTouchInit("event");
        return ErhaiTouchFailed;
    }
    FinishTouchInit(NULL);
    if (OutTouch != NULL) {
        *OutTouch = &mPointer;
    }
    return ErhaiTouchReady;
}

EFI_ABSOLUTE_POINTER_PROTOCOL *ErhaiEnsureTouchReady(UINTN *LoadMs)
{
    if (LoadMs != NULL) {
        *LoadMs = 0;
    }
    diag_u64                       Start  = counter();
    EFI_ABSOLUTE_POINTER_PROTOCOL *Touch  = NULL;
    ERHAI_TOUCH_STATUS             Status = ErhaiTouchStep(&Touch);
    while (Status == ErhaiTouchBusy) {
        touch_sleep_ms(1);
        Status = ErhaiTouchStep(&Touch);
    }
    if (LoadMs != NULL) {
        diag_u64 Freq = frequency();
        *LoadMs       = (Freq != 0) ? (UINTN)((counter() - Start) * 1000U / Freq) : 0;
    }
    return (Status == ErhaiTouchReady) ? Touch : NULL;
}""",
    "ErhaiTouch async startup",
)
touch_path.write_text(touch)

notouch_path = manager / "NoTouch.c"
notouch = notouch_path.read_text()
notouch = replace_once(
    notouch,
    "VOID ErhaiTouchRelease(VOID)\n",
    """ERHAI_TOUCH_STATUS ErhaiTouchStep(EFI_ABSOLUTE_POINTER_PROTOCOL **OutTouch)
{
    if (OutTouch != NULL) {
        *OutTouch = NULL;
    }
    return ErhaiTouchFailed;
}

VOID ErhaiTouchRelease(VOID)
""",
    "NoTouch async step",
)
notouch_path.write_text(notouch)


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
