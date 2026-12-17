// SPDX-License-Identifier: BSD-2-Clause-Patent
// Stand-alone opt-in application. No replacement Mu, NVRAM or slot mutation.
#include <Uefi.h>
#include <Guid/Fdt.h>
#include <Protocol/BlockIo.h>
#include <Protocol/Hash2.h>
#include <Protocol/PartitionInfo.h>
#include <Protocol/ServiceBinding.h>
#include <Protocol/SimpleFileSystem.h>
#include "Provider.h"
#include "Wire.h"

static EFI_BOOT_SERVICES *gBS;
static EFI_SYSTEM_TABLE *mSt;
static UINT16 mApid;
static EFI_GUID part_guid=EFI_PARTITION_INFO_PROTOCOL_GUID;
static EFI_GUID boot_uuid=RA_BOOT_GUID;
static EFI_GUID mac_esp_uuid=RA_MAC_ESP_GUID;
static EFI_GUID fs_guid=EFI_SIMPLE_FILE_SYSTEM_PROTOCOL_GUID;
static EFI_GUID hash_binding=EFI_HASH2_SERVICE_BINDING_PROTOCOL_GUID, hash_guid=EFI_HASH2_PROTOCOL_GUID;
static EFI_GUID sha256=EFI_HASH_ALGORITHM_SHA256_GUID;
static EFI_GUID block_guid=EFI_BLOCK_IO_PROTOCOL_GUID;
static EFI_GUID fdt_guid=FDT_TABLE_GUID;
static const UINT8 boot_hash[32]=RA_BOOT_HASH;
static const UINT8 mac_bin[32]=RA_MAC_BIN_HASH, mac_app[32]=RA_MAC_APP_HASH, mac_cfg[32]=RA_MAC_CFG_HASH;
static UINT8 block[131072] __attribute__((aligned(4096)));
static RA_PROVIDER provider;
static volatile const UINT32 mArmed=RA_REAL_INPUTS;
static struct ra_wire witness;

static UINT32 MmioRead32(UINTN a)
{
    UINT32 value=*(volatile UINT32 *)a;
    __asm__ volatile("dsb sy" : : : "memory");
    return value;
}
static VOID MmioWrite32(UINTN a, UINT32 v)
{
    *(volatile UINT32 *)a=v;
    __asm__ volatile("dsb sy" : : : "memory");
}
#define ERHAI_SPMI_CORE RA_SPMI_CORE
#define ERHAI_SPMI_CONFIG RA_SPMI_CONFIG
#define ERHAI_SPMI_OBSERVER RA_SPMI_OBSERVER
#define ERHAI_SPMI_CHANNELS RA_SPMI_CHANNELS
#define ERHAI_SDAM_PPID RA_SDAM_PPID
#define ERHAI_SDAM_OFFSET RA_SDAM_OFFSET
#include "ErhaiSdam.h"

static int eq(const VOID *a,const VOID *b,UINTN n)
{
    const UINT8 *aa=a, *bb=b;
    UINT8 bad=0;
    while(n--) bad |= *aa++ ^ *bb++;
    return !bad;
}

static UINT64 ticks(VOID)
{
    UINT64 v;
    __asm__ volatile("isb; mrs %0, cntvct_el0" : "=r"(v));
    return v;
}

static UINT64 frequency(VOID)
{
    UINT64 v;
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(v));
    return v;
}

// Validate the live translation rather than assuming a GCD descriptor makes
// an address safe. Only EL1 with MMU on, identity maps, and expected device
// or uncached attributes. EL2 permissions remain a hardware acceptance gate.
static int page(UINT64 addr, int write, int attrs)
{
    UINT64 par,x;
    __asm__ volatile("mrs %0, CurrentEL" : "=r"(x));
    if (x != 4) return 0;
    __asm__ volatile("mrs %0, sctlr_el1" : "=r"(x));
    if (!(x & 1)) return 0;
    if (write) __asm__ volatile("at s1e1w, %0; isb; mrs %1, par_el1" : "+r"(addr), "=r"(par));
    else       __asm__ volatile("at s1e1r, %0; isb; mrs %1, par_el1" : "+r"(addr), "=r"(par));
    if ((par & 1) || (par & 0x000ffffffffff000ULL) != (addr & ~4095ULL))
        return 0;
    x=par >> 56;
    int device=x==0 || x==4 || x==8 || x==12;
    return attrs == 0 ? device : (attrs == 1 ? (device || x==0x44) : 1);
}

static int span(UINT64 addr, UINT64 bytes, int wr, int attr)
{
    if (!bytes || addr + bytes < addr) return 0;
    UINT64 end=(addr + bytes - 1) & ~4095ULL;
    for (UINT64 p=addr & ~4095ULL; ; p+=4096) {
        if (!page(p,wr,attr)) return 0;
        if (p==end) return 1;
    }
}

static int s_read(VOID *ctx, stage0_u8 reg, stage0_u8 *value)
{
    if (reg < RA_SDAM_OFFSET || reg >= RA_SDAM_OFFSET + STAGE0_SDAM_BYTES) return -1;
    return ErhaiSdamIoRead8(ctx,reg,value);
}
static int s_write(VOID *ctx, stage0_u8 reg, stage0_u8 value)
{
    if (reg != RA_SDAM_OFFSET && reg != RA_SDAM_OFFSET + 1) return -1;
    return ErhaiSdamIoWrite8(ctx,reg,value);
}

static EFI_HANDLE partition(EFI_GUID *uuid, const CHAR16 *label)
{
    EFI_HANDLE *list=NULL, match=NULL;
    UINTN n=0;
    if (EFI_ERROR(gBS->LocateHandleBuffer(ByProtocol,&part_guid,NULL,&n,&list))) return NULL;
    for (UINTN i=0; i<n; ++i) {
        EFI_PARTITION_INFO_PROTOCOL *part;
        if (EFI_ERROR(gBS->HandleProtocol(list[i],&part_guid,(VOID **)&part)) || !part ||
            part->Type != PARTITION_TYPE_GPT || part->Revision != EFI_PARTITION_INFO_PROTOCOL_REVISION ||
            !eq(&part->Info.Gpt.UniquePartitionGUID,uuid,16)) continue;
        UINTN j=0;
        for (; label[j] && j<35; ++j)
            if (label[j]!=part->Info.Gpt.PartitionName[j]) break;
        if (match || label[j] || part->Info.Gpt.PartitionName[j]) {match=NULL;break;}
        match=list[i];
    }
    gBS->FreePool(list);
    return match;
}

struct Hash {
    EFI_SERVICE_BINDING_PROTOCOL *bind;
    EFI_HASH2_PROTOCOL *engine;
    EFI_HANDLE child;
};

static int hasher(struct Hash *h)
{
    h->child=NULL;
    return !EFI_ERROR(gBS->LocateProtocol(&hash_binding,NULL,(VOID **)&h->bind)) && h->bind &&
           !EFI_ERROR(h->bind->CreateChild(h->bind,&h->child)) && h->child &&
           !EFI_ERROR(gBS->HandleProtocol(h->child,&hash_guid,(VOID **)&h->engine)) && h->engine &&
           !EFI_ERROR(h->engine->HashInit(h->engine,&sha256));
}

static int done(struct Hash *h, const UINT8 *want, int ok)
{
    EFI_HASH2_OUTPUT d;
    int match=ok && !EFI_ERROR(h->engine->HashFinal(h->engine,&d)) && eq(d.Sha256Hash,want,32);
    if (h->child) h->bind->DestroyChild(h->bind,h->child);
    return match;
}

static int readback_boot(UINT64 timeout)
{
    EFI_HANDLE pos=partition(&boot_uuid,L"boot_a");
    EFI_BLOCK_IO_PROTOCOL *io;
    if (!pos || EFI_ERROR(gBS->HandleProtocol(pos,&block_guid,(VOID **)&io)) || !io || !io->Media ||
        !io->Media->MediaPresent || !io->Media->LogicalPartition || !io->Media->BlockSize)
        return 0;
    UINT32 size=io->Media->BlockSize, media=io->Media->MediaId;
    if ((size!=512 && size!=4096) || RA_BOOT_BYTES%size ||
        io->Media->LastBlock!=RA_BOOT_BYTES/size-1 || io->Media->IoAlign>4096 || (io->Media->IoAlign & (io->Media->IoAlign-1))) return 0;
    struct Hash h;
    int ok=hasher(&h);
    for (UINT64 at=0; ok && at<RA_BOOT_BYTES; at+=sizeof(block)) {
        UINTN n=RA_BOOT_BYTES-at < sizeof(block) ? (UINTN)(RA_BOOT_BYTES-at) : sizeof(block);
        ok=ticks()<timeout && !EFI_ERROR(io->ReadBlocks(io,media,at/size,n,block)) &&
            !EFI_ERROR(h.engine->HashUpdate(h.engine,block,n));
    }
    return done(&h,boot_hash,ok);
}

static int check_file(EFI_FILE_PROTOCOL *dir, CHAR16 *path, const UINT8 *digest, UINT64 size, UINT64 timeout)
{
    EFI_FILE_PROTOCOL *file=NULL;
    if (EFI_ERROR(dir->Open(dir,&file,path,EFI_FILE_MODE_READ,0)) || !file) return 0;
    struct Hash h;
    int ok=hasher(&h);
    UINT64 at=0;
    while (ok && at<size) {
        UINTN n=sizeof(block);
        if (size-at<n) n=(UINTN)(size-at);
        UINTN read=n;
        ok=ticks()<timeout && !EFI_ERROR(file->Read(file,&read,block)) && read==n &&
            !EFI_ERROR(h.engine->HashUpdate(h.engine,block,n));
        at+=n;
    }
    UINTN extra=1;
    if (ok) ok=!EFI_ERROR(file->Read(file,&extra,block)) && extra==0;
    file->Close(file);
    return done(&h,digest,ok);
}

static int check_mac_esp(UINT64 timeout)
{
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *fs;
    EFI_FILE_PROTOCOL *root=NULL;
    EFI_HANDLE h=partition(&mac_esp_uuid,L"macos_esp");
    if (!h || EFI_ERROR(gBS->HandleProtocol(h,&fs_guid,(VOID **)&fs)) ||
        !fs || EFI_ERROR(fs->OpenVolume(fs,&root)) || !root) return 0;
    int ok=check_file(root,L"\\EFI\\DARWIN\\BOOT.BIN",mac_bin,RA_MAC_BIN_BYTES,timeout) &&
           check_file(root,L"\\EFI\\UniXNU\\UniXNU.efi",mac_app,RA_MAC_APP_BYTES,timeout) &&
           check_file(root,L"\\EFI\\UniXNU\\unixnu.toml",mac_cfg,RA_MAC_CFG_BYTES,timeout);
    root->Close(root);
    return ok;
}

static const void *live_fdt(VOID)
{
    VOID *found=NULL;
    for (UINTN i=0; i<mSt->NumberOfTableEntries; ++i) {
        const EFI_CONFIGURATION_TABLE *e=&mSt->ConfigurationTable[i];
        if (!eq(&e->VendorGuid,&fdt_guid,16)) continue;
        if (found || !e->VendorTable) return NULL;
        found=e->VendorTable;
    }
    return found;
}

static EFI_STATUS EFIAPI Sample(VOID *ctx, struct ra_state *s, struct stage0_sdam_io *io)
{
    (VOID)ctx;
    if (!mArmed) return EFI_UNSUPPORTED; // compile fixture can never touch hardware
    const UINT64 fdt=(UINT64)live_fdt(), now=ticks(), hz=frequency();
    if (!fdt || !span(RA_MAILBOX,4096,0,1) || !span(fdt,40,0,2))
        return EFI_UNSUPPORTED;
    const volatile struct ra_wire *w=(const volatile struct ra_wire *)(RA_MAILBOX+RA_WIRE_OFFSET);
    const volatile stage0_u64 *r=(const volatile stage0_u64 *)w;
    stage0_u64 *out=(stage0_u64 *)&witness;
    for (unsigned i=0; i<sizeof(witness)/8; ++i) out[i]=r[i];
    if (!ra_wire_live(&witness,now,hz) || fdt!=witness.original_fdt) return EFI_NOT_READY;
    UINT32 bytes=stage0_fdt_u32((const void *)(fdt+4));
    if (!bytes || bytes>RA_DTB_WINDOW || !span(fdt,bytes,0,2) ||
        ra_fdt_profile((const void *)fdt,bytes)!=STAGE0_MODE_NORMAL) return EFI_NOT_READY;
    if (!span(RA_LEGACY_BASE,(RA_LEGACY_SLOTS-1)*RA_LEGACY_STRIDE+8,0,2) ||
        ra_android_mailbox((const void *)RA_LEGACY_BASE)!=RA_ANDROID_IDLE ||
        !readback_boot(now+hz*8) || !check_mac_esp(now+hz*8))
        return EFI_ACCESS_DENIED;
    if (!span(RA_SPMI_CORE,0x3000,0,0) || !span(RA_SPMI_CONFIG,4096,0,0) ||
        EFI_ERROR(ErhaiSdamFindEe0Apid(RA_SDAM_PPID,&mApid))) return EFI_NOT_READY;
    const UINT64 obs=RA_SPMI_OBSERVER + mApid*ERHAI_SPMI_OBSV_STRIDE;
    const UINT64 wr=RA_SPMI_CHANNELS + mApid*ERHAI_SPMI_CHNL_STRIDE;
    UINT8 identity=0;
    if (!span(obs,32,0,0) || !span(obs,32,1,0) || !span(wr,32,0,0) || !span(wr,32,1,0) ||
        EFI_ERROR(ErhaiSdamInit(io,&mApid)) ||
        EFI_ERROR(ErhaiSdamRead8(mApid,RA_SDAM_HEADER,&identity)) || identity!=RA_SDAM_ID)
        return EFI_NOT_READY;
    io->read8=s_read; io->write8=s_write;
    s->abi=RA_MAC_ABI; s->facts=RA_REQUIRED; s->slot=RA_SLOT_A;
    s->mode=STAGE0_MODE_NORMAL; s->legacy_android=RA_ANDROID_IDLE;
    s->session=witness.ticks; s->sdam_offset=RA_SDAM_OFFSET;
    return EFI_SUCCESS;
}

static VOID reset(VOID *ctx)
{
    EFI_SYSTEM_TABLE *t=ctx;
    t->RuntimeServices->ResetSystem(EfiResetCold,EFI_SUCCESS,0,NULL);
}


EFI_STATUS EFIAPI RaConfirm(EFI_SYSTEM_TABLE *t, RA_MAC_PROTOCOL *provider);
EFI_STATUS EFIAPI EfiMain(EFI_HANDLE self, EFI_SYSTEM_TABLE *t)
{
    (VOID)self;
    mSt=t; gBS=t->BootServices;
    EFI_STATUS status=RaInit(&provider,Sample,reset,t);
    return EFI_ERROR(status) ? status : RaConfirm(t,&provider.Api);
}
