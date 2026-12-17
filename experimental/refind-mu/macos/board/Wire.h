// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include "MacPolicy.h"
#include "stage0_fdt.h"
#include "BoardBuild.h"

#define RA_WIRE_OFFSET 0x80u
#define RA_WIRE_MAGIC  0x3154534557414852ULL /* "RHAWEST1", identification, not a signature */
#define RA_WIRE_MAX_AGE 120u

struct ra_wire {
    stage0_u64 magic, key0, key1, ticks, ticks_inverse, original_fdt;
};
typedef char ra_wire_disjoint[(RA_WIRE_OFFSET >= STAGE0_MAILBOX_USED &&
        RA_WIRE_OFFSET + sizeof(struct ra_wire) <= STAGE0_MAILBOX_BYTES) ? 1 : -1];

static inline int ra_name(const stage0_u8 *s, unsigned max, const char *want)
{
    for (unsigned i=0; i<max; ++i) {
        if (s[i] != (stage0_u8)want[i]) return 0;
        if (!s[i]) return 1;
    }
    return 0;
}

static inline int ra_slot_a(const stage0_u8 *s, unsigned bytes)
{
    const char prefix[]="androidboot.slot_suffix=";
    unsigned i=0, seen=0;
    while (i<bytes) {
        while (i<bytes && (s[i]==' ' || s[i]=='\t')) ++i;
        unsigned end=i;
        while (end<bytes && s[end]!=' ' && s[end]!='\t') ++end;
        if (end-i>=sizeof(prefix)-1) {
            unsigned j=0;
            while(j<sizeof(prefix)-1 && s[i+j]==(stage0_u8)prefix[j]) ++j;
            if (j==sizeof(prefix)-1) {
                if (seen || end-i!=j+2 || s[i+j]!='_' || s[i+j+1]!='a') return 0;
                seen=1;
            }
        }
        i=end;
    }
    return seen != 0;
}

static inline unsigned ra_fdt_profile(const void *fdt, unsigned size)
{
    const stage0_u8 *f=fdt;
    unsigned mode=stage0_fdt_bootmode(f,size,RA_CHARGER_TOKENS,sizeof(RA_CHARGER_TOKENS),
                                     RA_RECOVERY_TOKENS,sizeof(RA_RECOVERY_TOKENS));
    if (mode!=STAGE0_MODE_NORMAL) return STAGE0_MODE_INVALID;
    // The exact pinned parser just validated headers, bounds and structure.
    // Require one live chosen slot and the same CVP page before using DRAM.
    unsigned i=stage0_fdt_u32(f+8), strings=stage0_fdt_u32(f+12);
    unsigned end=i+stage0_fdt_u32(f+36), names=stage0_fdt_u32(f+32);
    unsigned depth=0,res=0,cvp=0,chosen=0,a=0,m=0,seen_res=0,seen_cvp=0;
    while (i<end) {
        unsigned token=stage0_fdt_u32(f+i);
        i+=4;
        if (token==1) {
            unsigned len=stage0_fdt_strlen(f+i,end-i);
            ++depth;
            if (depth==2) {
                chosen=ra_name(f+i,len+1,"chosen");
                res=ra_name(f+i,len+1,"reserved-memory");
                if (res && seen_res++) return STAGE0_MODE_INVALID;
            }
            if (depth==3 && res) {
                cvp=ra_name(f+i,len+1,RA_CVP_NAME);
                if (cvp && seen_cvp++) return STAGE0_MODE_INVALID;
            }
            i+=(len+4)&~3u;
        } else if (token==2) {
            if (depth==3) cvp=0;
            if (depth==2) res=chosen=0;
            --depth;
        } else if (token==3) {
            unsigned n=stage0_fdt_u32(f+i), name=stage0_fdt_u32(f+i+4);
            const stage0_u8 *key=f+strings+name;
            i+=8;
            if (depth==2 && chosen && ra_name(key,names-name,"bootargs"))
                a=ra_slot_a(f+i,n-1);
            if (depth==3 && cvp && ra_name(key,names-name,"reg")) {
                if (m || n!=16 || stage0_fdt_u32(f+i)!=0 ||
                    stage0_fdt_u32(f+i+4)!=RA_MAILBOX || stage0_fdt_u32(f+i+8)!=0 ||
                    stage0_fdt_u32(f+i+12)<STAGE0_MAILBOX_BYTES)
                    return STAGE0_MODE_INVALID;
                m=1;
            }
            i+=(n+3)&~3u;
        } else if (token==9) {
            return a && m ? mode : STAGE0_MODE_INVALID;
        }
    }
    return STAGE0_MODE_INVALID;
}

static inline int ra_wire_live(const struct ra_wire *w, stage0_u64 ticks, stage0_u64 hz)
{
    return w->magic == RA_WIRE_MAGIC && w->key0 == RA_KEY0 && w->key1 == RA_KEY1 &&
           w->ticks && w->ticks == ~w->ticks_inverse && w->original_fdt &&
           hz >= 1000000 && hz <= 1000000000 && ticks >= w->ticks &&
           ticks - w->ticks <= hz * RA_WIRE_MAX_AGE;
}

static inline unsigned ra_android_mailbox(const volatile void *request)
{
    for (unsigned i = 0; i < RA_LEGACY_SLOTS; ++i) {
        const volatile stage0_u64 *word = (const volatile stage0_u64 *)
                                        ((const volatile stage0_u8 *)request + i * RA_LEGACY_STRIDE);
        if (*word == RA_ANDROID_WORD) return RA_ANDROID_PENDING;
    }
    return RA_ANDROID_IDLE;
}
