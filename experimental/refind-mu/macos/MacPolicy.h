// SPDX-License-Identifier: BSD-2-Clause-Patent
// BootHandoff.h (from the pinned upstream) brings in stage0_handoff.h.
#pragma once
#include "BootHandoff.h"
#include "MacAbi.h"

enum ra_facts {
    RA_VERIFIED_ROUTER = 1u << 0, // measured current AND next boot use same outer router
    RA_VERIFIED_SHIM   = 1u << 1, // pinned v0.11.1 ABI, non-overlapping load window
    RA_VERIFIED_ESP    = 1u << 2, // unambiguous separate macos_esp and matching volumes
    RA_VERIFIED_SPMI   = 1u << 3, // verified private provider for pinned SDAM access
    RA_VERIFIED_DRAM   = 1u << 4, // mapped/validated v0.11.1 same-boot handoff area
    RA_VERIFIED_RESET  = 1u << 5, // cold reset observed to retain SDAM and not switch slots
    RA_HAVE_ANDROID    = 1u << 6, // original dispatcher/kernel remain intact
};
#define RA_REQUIRED ((1u << 7) - 1u)

enum ra_slot { RA_SLOT_UNKNOWN, RA_SLOT_A, RA_SLOT_B };
enum ra_android_request { RA_ANDROID_UNKNOWN, RA_ANDROID_IDLE, RA_ANDROID_PENDING };

struct ra_state {
    unsigned abi;
    unsigned facts;
    unsigned slot;
    unsigned mode;
    unsigned legacy_android;
    stage0_u64 session;
    stage0_u8 sdam_offset;
};

// The board adapter, NOT the application or a JSON file, supplies this state.
// It must remeasure before write/dispatch and prove the original normal path.
typedef void (*ra_reset_fn)(void *ctx);

enum ra_result {
    RA_UNSUPPORTED, RA_FOREIGN_REQUEST, RA_PAUSED, RA_IO_ERROR,
    RA_RESET_RETURNED, RA_DIRTY
};
enum ra_lane { RA_ROUTE_A, RA_MACOS };

int ra_mac_ready(const struct ra_state *s, const struct stage0_sdam_io *io);
enum ra_result ra_mac_once(const struct ra_state *s, const struct stage0_sdam_io *io,
                           stage0_u64 session, ra_reset_fn reset, void *data);
enum ra_lane ra_choose(const struct ra_state *s, const struct stage0_sdam_io *io,
                       volatile void *same_boot, unsigned bytes);
