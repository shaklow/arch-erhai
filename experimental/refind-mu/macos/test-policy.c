// SPDX-License-Identifier: BSD-2-Clause-Patent
// Exercises actual pinned Stage0 serialization plus optional handoff logic.
// Both the PMIC transport and current hardware capability are fixtures only.
#include "MacPolicy.h"

static unsigned reads, writes, resets, fail_read, fail_write, force_fail_clear, foreign_return;
static stage0_u8 bytes[256];
static stage0_u64 mailbox[STAGE0_MAILBOX_BYTES / sizeof(stage0_u64)];
static struct ra_state st;
static struct stage0_sdam_io io;
static unsigned checks, reset_run;

#ifndef NO_LIBC
#include <stdio.h>
#include <stdlib.h>
static void fail(unsigned line) { fprintf(stderr, "failed line %u\n", line); abort(); }
#else
static __attribute__((noreturn)) void exit_status(unsigned rc) {
    register unsigned long x0 __asm__("x0") = rc;
    register unsigned long x8 __asm__("x8") = 93;
    __asm__ volatile("svc #0" : : "r"(x0), "r"(x8) : "memory");
    __builtin_unreachable();
}
static void fail(unsigned line) { exit_status(1 + line % 255); }
#endif
#define T(x) do { ++checks; if (!(x)) fail(__LINE__); } while (0)

static int read_byte(void *ctx, stage0_u8 index, stage0_u8 *out)
{
    T(ctx == bytes);
    if (++reads == fail_read)
        return -1;
    *out = bytes[index];
    return 0;
}

static int write_byte(void *ctx, stage0_u8 index, stage0_u8 value)
{
    T(ctx == bytes && index >= io.base && index <= io.base + 1);
    if (++writes == fail_write || (force_fail_clear && value == 0))
        return -1;
    bytes[index] = value;
    return 0;
}

static void start(void)
{
    for (unsigned i=0; i<sizeof(bytes); ++i) bytes[i]=0;
    for (unsigned i=0; i<sizeof(mailbox)/sizeof(mailbox[0]); ++i) mailbox[i]=0;
    reads = writes = resets = fail_read = fail_write = force_fail_clear = foreign_return = reset_run = 0;
    st.abi = RA_MAC_ABI;
    st.facts = RA_REQUIRED;
    st.slot = RA_SLOT_A;
    st.mode = STAGE0_MODE_NORMAL;
    st.legacy_android = RA_ANDROID_IDLE;
    st.session = 0x432102;
    st.sdam_offset = 0x50;
    io.read8 = read_byte;
    io.write8 = write_byte;
    io.ctx = bytes;
    io.base = st.sdam_offset;
}

static void pair(unsigned id)
{
    bytes[io.base] = (stage0_u8)id;
    bytes[io.base + 1] = (stage0_u8)~id;
}

static void reset(void *x)
{
    unsigned target;
    struct stage0_record r;
    T(x == mailbox);
    T(stage0_sdam_request_read(&io, &target) && target == STAGE0_ID_MACOS);
    ++resets;
    if (foreign_return)
        pair(STAGE0_ID_ANDROID);
    if (reset_run) {
        // Distinct cold-boot session; request survives independently.
        st.session++;
        T(ra_choose(&st, &io, mailbox, sizeof(mailbox)) == RA_MACOS);
        T(stage0_handoff_consume(mailbox, &r));
        T(r.target == STAGE0_ID_MACOS && r.request_target == STAGE0_ID_MACOS &&
          r.flags == (STAGE0_HF_HAVE_ANDROID | STAGE0_HF_REQ_CLEARED) &&
          r.boot_mode == STAGE0_MODE_NORMAL);
        T(!stage0_handoff_consume(mailbox, &r));
        T(ra_choose(&st, &io, mailbox, sizeof(mailbox)) == RA_ROUTE_A);
    }
}

static enum ra_result request(void) { return ra_mac_once(&st, &io, st.session, reset, mailbox); }
static enum ra_lane route(void) { return ra_choose(&st, &io, mailbox, sizeof(mailbox)); }

static void tests(void)
{
    start(); T(ra_mac_ready(&st, &io) && !writes);
    T(ra_mac_once(&st,&io,st.session + 1,reset,mailbox) == RA_UNSUPPORTED && !writes);
    start(); reset_run=1; T(request() == RA_RESET_RETURNED && resets == 1);
    T(!bytes[io.base] && !bytes[io.base+1] && !bytes[io.base+2]);
    start(); T(request() == RA_RESET_RETURNED && resets == 1 && !bytes[io.base+1]);
    start(); foreign_return=1; T(request() == RA_DIRTY && resets == 1 && bytes[io.base] == STAGE0_ID_ANDROID);
    start(); T(route() == RA_ROUTE_A && !writes);
    for (unsigned i=0; i<7; ++i) {
        start(); st.facts &= ~(1u << i);
        T(!ra_mac_ready(&st,&io) && request() == RA_UNSUPPORTED && route() == RA_ROUTE_A && !reads && !writes);
    }
    for (unsigned slot=RA_SLOT_UNKNOWN; slot <= RA_SLOT_B; slot += 2) {
        start(); st.slot=slot; pair(STAGE0_ID_MACOS);
        T(request() == RA_UNSUPPORTED && route() == RA_ROUTE_A && !reads && !writes);
    }
    for (unsigned mode=STAGE0_MODE_NORMAL+1; mode<4; ++mode) {
        start(); st.mode=mode; pair(STAGE0_ID_MACOS);
        T(request() == RA_UNSUPPORTED && route() == RA_ROUTE_A && !reads && !writes);
    }
    for (unsigned id=STAGE0_ID_ANDROID; id<=STAGE0_ID_MENU; ++id) {
        if (id == STAGE0_ID_MACOS) continue;
        start(); pair(id);
        T(request() == RA_FOREIGN_REQUEST && route() == RA_ROUTE_A && !writes && bytes[io.base] == id);
    }
    start(); bytes[io.base+1]=5; T(request() == RA_FOREIGN_REQUEST && route() == RA_ROUTE_A && !writes);
    start(); st.legacy_android=RA_ANDROID_PENDING; pair(STAGE0_ID_MACOS);
    T(request() == RA_UNSUPPORTED && route() == RA_ROUTE_A && writes == 2 && !bytes[io.base+1]);
    for (unsigned kind=RA_ANDROID_UNKNOWN; kind<=99u; kind+=99u) {
        start(); st.legacy_android=kind; pair(STAGE0_ID_MACOS);
        T(request() == RA_UNSUPPORTED && route() == RA_ROUTE_A && !reads && !writes);
    }
    start(); bytes[io.base+2]=2; bytes[io.base+3]=(stage0_u8)~2u;
    T(request() == RA_PAUSED && !writes); pair(STAGE0_ID_MACOS);
    T(route() == RA_ROUTE_A && bytes[io.base+2] == 2 && !bytes[io.base]);
    start(); bytes[io.base+4]=0x20; bytes[io.base+5]=(stage0_u8)~0x20u;
    T(request() == RA_PAUSED && !writes && bytes[io.base+4] == 0x20);
    start(); bytes[io.base+3]=2; pair(STAGE0_ID_MACOS);
    T(route() == RA_ROUTE_A && !writes);
    start(); bytes[io.base+5]=2; T(request() == RA_IO_ERROR && !writes);
    start(); pair(STAGE0_ID_MACOS); force_fail_clear=1;
    T(route() == RA_ROUTE_A && !mailbox[STAGE0_HANDOFF_OFFSET/8]);
    start(); pair(STAGE0_ID_MACOS); fail_read=9;
    T(route() == RA_ROUTE_A && !mailbox[STAGE0_HANDOFF_OFFSET/8]);
    start(); fail_write=2; force_fail_clear=1;
    T(request() == RA_DIRTY && !resets);
    start(); pair(STAGE0_ID_MACOS);
    T(ra_choose(&st,&io,mailbox,32) == RA_ROUTE_A && !reads && !writes);
    for (unsigned i=1; i<=12; ++i) {
        start(); fail_read=i;
        T(request() == RA_IO_ERROR && !resets && !bytes[io.base] && !bytes[io.base+1]);
    }
    for (unsigned i=1; i<=2; ++i) {
        start(); fail_write=i;
        T(request() == RA_IO_ERROR && !resets && !bytes[io.base] && !bytes[io.base+1]);
    }
}
#ifdef NO_LIBC
__attribute__((noreturn)) void _start(void) { tests(); exit_status(0); }
#else
int main(void) { tests(); printf("%u policy assertions passed\n", checks); return 0; }
#endif
