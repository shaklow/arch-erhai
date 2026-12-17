// SPDX-License-Identifier: BSD-2-Clause-Patent
// Firmware-side adapter; stock Omarchy Mu does not register one.
#pragma once
#include <Uefi.h>
#include "MacPolicy.h"

typedef EFI_STATUS (EFIAPI *RA_SAMPLE)(VOID *Context, struct ra_state *State, struct stage0_sdam_io *Sdam);

typedef struct {
    RA_MAC_PROTOCOL Api; // offset zero for Self -> provider
    RA_SAMPLE Sample;
    ra_reset_fn ColdReset;
    VOID *Board;
    UINT64 Issued;
    BOOLEAN Busy;
    BOOLEAN Blocked;
} RA_PROVIDER;

EFI_STATUS EFIAPI RaRegister(EFI_BOOT_SERVICES *Boot, EFI_HANDLE *Handle, RA_PROVIDER *Provider,
                             RA_SAMPLE ReadVerifiedLiveState, ra_reset_fn ColdReset, VOID *Board);

EFI_STATUS EFIAPI RaInit(RA_PROVIDER *Provider, RA_SAMPLE Sample, ra_reset_fn Reset, VOID *Board);
