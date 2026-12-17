// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "MacPolicy.h"

static int profile(const struct ra_state *s, const struct stage0_sdam_io *io)
{
    return s && s->abi == RA_MAC_ABI && s->facts == RA_REQUIRED && s->session &&
           s->slot == RA_SLOT_A && s->mode == STAGE0_MODE_NORMAL &&
           stage0_sdam_io_valid(io) && io->read8 && io->write8 && s->sdam_offset == io->base;
}

static int request_pair(const struct stage0_sdam_io *io, stage0_u8 p[2])
{
    return io->read8(io->ctx, io->base + STAGE0_SDAM_REQ_OFFSET, &p[0]) == 0 &&
           io->read8(io->ctx, io->base + STAGE0_SDAM_REQ_OFFSET + 1, &p[1]) == 0;
}

static int read_guard(const struct stage0_sdam_io *io, struct stage0_guard *g)
{
    stage0_u8 bytes[STAGE0_SDAM_GUARD_BYTES], v;
    for (unsigned i = 0; i < sizeof(bytes); ++i) {
        if (io->read8(io->ctx, io->base + STAGE0_SDAM_GUARD_OFFSET + i, bytes + i) != 0)
            return 0;
    }
    // The upstream diagnostic decoder can ignore a torn individual pair.
    // An optional writer must not treat an unreadable guard as healthy.
    for (unsigned i = 0; i < sizeof(bytes); i += 2) {
        if (bytes[i] == 0 && bytes[i + 1] == 0)
            continue;
        if (!stage0_pair_decode(bytes[i], bytes[i + 1], &v) ||
            (i != 2 && v > STAGE0_ATTEMPT_CAP))
            return 0;
    }
    (void)stage0_sdam_decode_guard(bytes, g);
    return 1;
}

static int paused(const struct stage0_guard *g)
{
    struct stage0_record r;
    stage0_record_zero(&r);
    r.attempts[STAGE0_ATTEMPT_BOOT_BIN] = g->boot_bin;
    r.attempts[STAGE0_ID_MACOS] = g->macos;
    // Do not rely on fallback ROMs to permit more attempts. Upstream still
    // controls recovery within the independent environment after handoff.
    return g->launcher >= BOOT_GUARD_PAUSE_ATTEMPTS || boot_entry_should_pause("macos", &r, 0);
}

int ra_mac_ready(const struct ra_state *s, const struct stage0_sdam_io *io)
{
    stage0_u8 pair[2];
    struct stage0_guard g;
    return profile(s, io) && s->legacy_android == RA_ANDROID_IDLE &&
           request_pair(io, pair) && !pair[0] && !pair[1] &&
           read_guard(io, &g) && !paused(&g);
}

static int cleanup_ours(const struct stage0_sdam_io *io)
{
    stage0_u8 pair[2];
    const stage0_u8 mac = STAGE0_ID_MACOS, inverse = (stage0_u8)~STAGE0_ID_MACOS;
    if (!request_pair(io, pair))
        return 0; // Uncertain; never blindly erase an unreadable pair.
    if (!pair[0] && !pair[1])
        return 1;
    // Preserve a foreign request even if the reboot service returned.
    if ((pair[0] != mac && pair[0] != 0) || (pair[1] != inverse && pair[1] != 0))
        return 0;
    return stage0_sdam_request_clear(io);
}

enum ra_result ra_mac_once(const struct ra_state *s, const struct stage0_sdam_io *io,
                           stage0_u64 session, ra_reset_fn reset, void *data)
{
    stage0_u8 pair[2];
    struct stage0_guard g;
    unsigned id;
    if (!profile(s, io) || !reset || session != s->session || s->legacy_android != RA_ANDROID_IDLE)
        return RA_UNSUPPORTED;
    if (!request_pair(io, pair))
        return RA_IO_ERROR;
    if (pair[0] || pair[1])
        return RA_FOREIGN_REQUEST;
    if (!read_guard(io, &g))
        return RA_IO_ERROR;
    if (paused(&g))
        return RA_PAUSED;
    if (stage0_sdam_request_write(io, STAGE0_ID_MACOS) != 0 ||
        !stage0_sdam_request_read(io, &id) || id != STAGE0_ID_MACOS)
        return cleanup_ours(io) ? RA_IO_ERROR : RA_DIRTY;
    reset(data);
    return cleanup_ours(io) ? RA_RESET_RETURNED : RA_DIRTY;
}

enum ra_lane ra_choose(const struct ra_state *s, const struct stage0_sdam_io *io,
                       volatile void *same_boot, unsigned bytes)
{
    struct stage0_guard g;
    struct stage0_in in;
    struct stage0_out out;
    unsigned id, hf;
    // Unknown platform, charge/recovery, slot B, ambiguous Android priority,
    // or unsafe memory: no writes, jump only via original documented route.
    if (!profile(s, io) || (s->legacy_android != RA_ANDROID_IDLE && s->legacy_android != RA_ANDROID_PENDING) ||
        !same_boot || ((stage0_u64)(unsigned long long)same_boot & 7) ||
        bytes < STAGE0_MAILBOX_USED)
        return RA_ROUTE_A;
    if (!stage0_sdam_request_read(io, &id) || id != STAGE0_ID_MACOS || !read_guard(io, &g))
        return RA_ROUTE_A;
    if (s->legacy_android == RA_ANDROID_PENDING || paused(&g)) {
        // We understand both the private provider's priority and this
        // exact, valid macOS pair. Never touch the Android request/guards.
        (void)stage0_sdam_request_clear(io);
        return RA_ROUTE_A;
    }
    in.can_run = in.have_android = in.have_uefi = 1;
    in.boot_mode = s->mode;
    in.request_target = id;
    in.keys = 0;
    stage0_decide(&in, &out);
    hf = stage0_finalize_decision(&in, &out, out.clear_request && stage0_sdam_request_clear(io));
    if (out.dest != STAGE0_DEST_UEFI || out.target != STAGE0_ID_MACOS ||
        !(hf & STAGE0_HF_REQ_CLEARED))
        return RA_ROUTE_A;
    stage0_emit_handoff(same_boot, &in, &out, hf, &g);
    return RA_MACOS;
}
