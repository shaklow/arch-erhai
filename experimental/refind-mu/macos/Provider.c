// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "Provider.h"

static EFI_STATUS EFIAPI Probe(RA_MAC_PROTOCOL *self, RA_MAC_STATUS *out)
{
    if (!self || !out)
        return EFI_INVALID_PARAMETER;
    RA_PROVIDER *p = (RA_PROVIDER *)self;
    struct ra_state s;
    struct stage0_sdam_io io;
    out->Revision = RA_MAC_ABI;
    out->Flags = 0;
    out->Session = 0;
    if (p->Busy || p->Blocked)
        return EFI_ACCESS_DENIED;
    p->Busy = TRUE;
    p->Issued = 0;
    EFI_STATUS rc = p->Sample(p->Board, &s, &io);
    if (!EFI_ERROR(rc)) {
        rc = EFI_NOT_READY;
        if (ra_mac_ready(&s, &io)) {
            p->Issued = out->Session = s.session;
            out->Flags = RA_MAC_READY;
            rc = EFI_SUCCESS;
        }
    }
    p->Busy = FALSE;
    return rc;
}

static EFI_STATUS EFIAPI RequestOnce(RA_MAC_PROTOCOL *self, UINT64 ticket)
{
    if (!self)
        return EFI_INVALID_PARAMETER;
    RA_PROVIDER *p = (RA_PROVIDER *)self;
    struct ra_state s;
    struct stage0_sdam_io io;
    if (p->Busy || p->Blocked || !ticket || p->Issued != ticket)
        return EFI_ACCESS_DENIED;
    p->Busy = TRUE;
    p->Issued = 0; // Single use; do not let an earlier picker confirmation replay.
    EFI_STATUS rc = p->Sample(p->Board, &s, &io);
    if (!EFI_ERROR(rc)) {
        switch (ra_mac_once(&s, &io, ticket, p->ColdReset, p->Board)) {
        case RA_UNSUPPORTED: case RA_FOREIGN_REQUEST: case RA_PAUSED:
            rc = EFI_ACCESS_DENIED;
            break;
        case RA_RESET_RETURNED:
            rc = EFI_ABORTED;
            break;
        case RA_DIRTY:
            p->Blocked = TRUE;
            rc = EFI_COMPROMISED_DATA;
            break;
        default:
            rc = EFI_DEVICE_ERROR;
            break;
        }
    }
    p->Busy = FALSE;
    return rc;
}

EFI_STATUS EFIAPI RaInit(RA_PROVIDER *p, RA_SAMPLE sample, ra_reset_fn reset, VOID *board)
{
    if (!p || !sample || !reset)
        return EFI_INVALID_PARAMETER;
    p->Api.Revision = RA_MAC_ABI;
    p->Api.Probe = Probe;
    p->Api.RequestOnce = RequestOnce;
    p->Sample = sample;
    p->ColdReset = reset;
    p->Board = board;
    p->Issued = 0;
    p->Busy = p->Blocked = FALSE;
    return EFI_SUCCESS;
}

EFI_STATUS EFIAPI RaRegister(EFI_BOOT_SERVICES *bs, EFI_HANDLE *handle, RA_PROVIDER *p,
                             RA_SAMPLE sample, ra_reset_fn reset, VOID *board)
{
    EFI_GUID guid = RA_MAC_GUID;
    RA_MAC_PROTOCOL *already = NULL;
    if (!bs || !handle || !p || !sample || !reset)
        return EFI_INVALID_PARAMETER;
    EFI_STATUS rc = bs->LocateProtocol(&guid, NULL, (VOID **)&already);
    if (rc != EFI_NOT_FOUND) // Refuse any other or already-registered provider.
        return EFI_ACCESS_DENIED;
    // The driver must keep Provider and Board live until firmware exit.
    // Register only from a trusted exact board bind, never from a config file.
    rc=RaInit(p,sample,reset,board);
    if (EFI_ERROR(rc)) return rc;
    return bs->InstallProtocolInterface(handle,&guid,EFI_NATIVE_INTERFACE,&p->Api);
}
