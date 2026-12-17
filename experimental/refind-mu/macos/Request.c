// SPDX-License-Identifier: BSD-2-Clause-Patent
// The UI calls a supplied, verified provider. It contains NO device I/O,
// Runtime Services reset, variable access, loader chaining or slot writes.
#include <Uefi.h>
#include "MacAbi.h"

static EFI_STATUS Print(EFI_SYSTEM_TABLE *t, CHAR16 *msg, EFI_STATUS status)
{
    if (t->ConOut && t->ConOut->OutputString)
        t->ConOut->OutputString(t->ConOut, msg);
    return status;
}

EFI_STATUS EFIAPI RaConfirm(EFI_SYSTEM_TABLE *t, RA_MAC_PROTOCOL *p)
{
    EFI_BOOT_SERVICES *bs = t->BootServices;
    RA_MAC_STATUS status = {0, 0, 0};
    EFI_EVENT ev[2], timer;
    EFI_INPUT_KEY key;
    UINTN which;
    if (!p ||
        p->Revision != RA_MAC_ABI || !p->Probe || !p->RequestOnce ||
        EFI_ERROR(p->Probe(p, &status)) || status.Revision != RA_MAC_ABI ||
        status.Flags != RA_MAC_READY || !status.Session)
        return Print(t, L"macOS is not enabled: no verified Route A handoff.\r\n", EFI_UNSUPPORTED);
    if (!t->ConIn || !t->ConIn->WaitForKey || !t->ConIn->ReadKeyStroke || !t->ConIn->Reset ||
        EFI_ERROR(t->ConIn->Reset(t->ConIn, FALSE)) ||
        EFI_ERROR(bs->CreateEvent(EVT_TIMER, TPL_APPLICATION, NULL, NULL, &timer)))
        return EFI_NOT_READY;
    ev[0] = timer;
    ev[1] = t->ConIn->WaitForKey;
    if (EFI_ERROR(bs->SetTimer(timer, TimerRelative, 150000000ULL))) {
        bs->CloseEvent(timer);
        return EFI_NOT_READY;
    }
    // An EFI keyboard press that selected the rEFInd item is not consent.
    // Reset clears buffered input before arming this explicit confirmation.
    Print(t, L"Restart once into the separate macOS environment?\r\n"
             L"Press M to confirm within 15 seconds; anything else cancels.\r\n", EFI_SUCCESS);
    EFI_STATUS waited = bs->WaitForEvent(2, ev, &which);
    bs->CloseEvent(timer);
    if (EFI_ERROR(waited) || which != 1 ||
        EFI_ERROR(t->ConIn->ReadKeyStroke(t->ConIn, &key)) ||
        (key.UnicodeChar != L'm' && key.UnicodeChar != L'M'))
        return Print(t, L"Cancelled; no request was made.\r\n", EFI_ABORTED);
    EFI_STATUS started = p->RequestOnce(p, status.Session);
    return Print(t, L"macOS restart did not complete. Check handoff state before retrying.\r\n",
                 EFI_ERROR(started) ? started : EFI_ABORTED);
}

EFI_STATUS EFIAPI EfiMain(EFI_HANDLE self, EFI_SYSTEM_TABLE *t)
{
    EFI_GUID guid = RA_MAC_GUID;
    RA_MAC_PROTOCOL *p = NULL;
    (VOID)self;
    if (EFI_ERROR(t->BootServices->LocateProtocol(&guid,NULL,(VOID **)&p))) p=NULL;
    return RaConfirm(t,p);
}
