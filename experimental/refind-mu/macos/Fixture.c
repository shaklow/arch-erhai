// SPDX-License-Identifier: BSD-2-Clause-Patent
// This application's fake SDAM, boot slot and separate environment only
// exercise AAVMF in a virtual machine. NOT a hardware driver or boot image.
#include "Provider.h"
static RA_PROVIDER provider;
static EFI_SYSTEM_TABLE *table;
static stage0_u8 regs[256];
static stage0_u64 dram[STAGE0_MAILBOX_BYTES / sizeof(stage0_u64)];
static unsigned writes, resets, success;

static int rd(void *ctx, stage0_u8 byte, stage0_u8 *out)
{
    (VOID)ctx;
    *out = regs[byte];
    return 0;
}
static int wr(void *ctx, stage0_u8 byte, stage0_u8 value)
{
    (VOID)ctx;
    if (byte != 0x50 && byte != 0x51)
        return -1;
    ++writes;
    regs[byte] = value;
    return 0;
}

static EFI_STATUS EFIAPI Sample(VOID *ctx, struct ra_state *s, struct stage0_sdam_io *io)
{
    (VOID)ctx;
    s->abi = RA_MAC_ABI;
    s->facts = RA_REQUIRED;
    s->slot = RA_SLOT_A;
    s->mode = STAGE0_MODE_NORMAL;
    s->legacy_android = RA_ANDROID_IDLE;
    s->session = 0xa5 + resets;
    s->sdam_offset = 0x50;
    io->base = s->sdam_offset;
    io->read8 = rd;
    io->write8 = wr;
    io->ctx = NULL;
    return EFI_SUCCESS;
}

static void MockReset(void *ctx)
{
    struct ra_state s;
    struct stage0_sdam_io io;
    struct stage0_record r;
    ++resets;
    if (EFI_ERROR(Sample(ctx,&s,&io)) ||
        ra_choose(&s,&io,dram,sizeof(dram)) != RA_MACOS ||
        !stage0_handoff_consume(dram,&r) || r.target != STAGE0_ID_MACOS ||
        !(r.flags & STAGE0_HF_REQ_CLEARED) ||
        ra_choose(&s,&io,dram,sizeof(dram)) != RA_ROUTE_A)
        return;
    success = 1;
}

EFI_STATUS EFIAPI RequestApp(EFI_HANDLE self, EFI_SYSTEM_TABLE *t);

EFI_STATUS EFIAPI EfiMain(EFI_HANDLE self, EFI_SYSTEM_TABLE *t)
{
    EFI_GUID guid = RA_MAC_GUID;
    table = t;
    if (EFI_ERROR(RaRegister(t->BootServices,&self,&provider,Sample,MockReset,table)))
        return EFI_UNSUPPORTED;
    EFI_STATUS status = RequestApp(self, t);
    t->BootServices->UninstallProtocolInterface(self,&guid,&provider.Api);
    if (status == EFI_ABORTED && success && resets == 1 && writes == 4) {
        t->ConOut->OutputString(t->ConOut,L"ROUTE A FIXTURE: REQUEST CONSUMED EXACTLY ONCE\r\n");
        return EFI_SUCCESS;
    }
    if (status == EFI_ABORTED && !writes && !resets) {
        t->ConOut->OutputString(t->ConOut,L"ROUTE A FIXTURE: CANCELLED WITHOUT WRITES\r\n");
        return EFI_SUCCESS;
    }
    t->ConOut->OutputString(t->ConOut,L"ROUTE A FIXTURE ERROR\r\n");
    return EFI_ABORTED;
}
