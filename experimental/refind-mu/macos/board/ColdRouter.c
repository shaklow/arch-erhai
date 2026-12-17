// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "Wire.h"
// Public v0.12.0 Stage 0 MMIO helpers copied verbatim after source-pin check.
#include "Stage0Hw.inc"

static volatile const stage0_u32 cold_armed=RA_REAL_INPUTS;
static const struct stage0_meta hw = {
    .spmi_core=RA_SPMI_CORE, .spmi_cnfg=RA_SPMI_CONFIG,
    .spmi_obsv=RA_SPMI_OBSERVER, .spmi_chnl=RA_SPMI_CHANNELS
};

// Called only by ColdEntry.S. A zero result always preserves the Route A path.
stage0_u64 RouteChooseCold(const void *fdt, stage0_u64 image)
{
    stage0_u64 here=(stage0_u64)(unsigned long long)fdt, tick;
    volatile struct ra_wire *w = (void *)(RA_MAILBOX + RA_WIRE_OFFSET);
    unsigned remaining;
    if (!cold_armed || !check_el1_mmu_off() || image != RA_KERNEL_LOAD ||
        here < image + RA_IMAGE_END || here >= RA_INITRD_TOP)
        return 0;
    remaining = (unsigned)(RA_INITRD_TOP - here);
    if (remaining > RA_DTB_WINDOW) remaining = RA_DTB_WINDOW;
    if (ra_fdt_profile(fdt, remaining) != STAGE0_MODE_NORMAL)
        return 0;
    w->magic = 0;
    stage0_mb();
    cache_clean_inval(RA_MAILBOX, STAGE0_MAILBOX_BYTES);
    unsigned android=ra_android_mailbox((const void *)RA_LEGACY_BASE);
    if (!spmi_ready(&hw)) return 0;
    int apid = spmi_find_ee0(&hw, RA_SDAM_PPID);
    stage0_u8 ident;
    if (apid < 0 || spmi_read8(&hw, apid, RA_SDAM_HEADER, &ident) != 0 || ident != RA_SDAM_ID)
        return 0;
    struct s0_sdam_ctx sc = {&hw, apid};
    struct stage0_sdam_io io = {s0_sdam_read8,s0_sdam_write8,&sc,RA_SDAM_OFFSET};
    tick=read_ticks();
    if (!tick) return 0;
    struct ra_state facts={RA_MAC_ABI,RA_REQUIRED,RA_SLOT_A,STAGE0_MODE_NORMAL,
                           android,tick,RA_SDAM_OFFSET};
    if (ra_choose(&facts,&io,(void *)RA_MAILBOX,STAGE0_MAILBOX_BYTES) == RA_MACOS) {
        cache_clean_inval(RA_MAILBOX,STAGE0_MAILBOX_BYTES);
        return image + RA_SHIM_OFFSET;
    }
    if (ra_mac_ready(&facts,&io)) {
        w->key0=RA_KEY0; w->key1=RA_KEY1; w->ticks=tick; w->ticks_inverse=~tick; w->original_fdt=here;
        stage0_mb();
        w->magic=RA_WIRE_MAGIC;
        cache_clean_inval(RA_MAILBOX,STAGE0_MAILBOX_BYTES);
    }
    return 0;
}
