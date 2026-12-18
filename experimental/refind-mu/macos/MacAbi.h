// SPDX-License-Identifier: BSD-2-Clause-Patent
// Optional Route A -> separate v0.12.2 macOS environment. Not a trust boundary.
#pragma once

#define RA_MAC_ABI 1U
#define RA_MAC_GUID {0x3f9ae4c5,0x1ff3,0x451e,{0x8d,0x94,0x37,0xb1,0x23,0x0f,0x4e,0xc7}}
#define RA_MAC_READY 1U

#ifdef EFIAPI
typedef struct {
    UINT32 Revision;
    UINT32 Flags;
    UINT64 Session;
} RA_MAC_STATUS;

typedef struct RA_MAC_PROTOCOL RA_MAC_PROTOCOL;
struct RA_MAC_PROTOCOL {
    UINT32 Revision;
    EFI_STATUS (EFIAPI *Probe)(RA_MAC_PROTOCOL *Self, RA_MAC_STATUS *Out);
    // The provider must revalidate the session and current boot facts, own
    // exclusive request I/O, and control cold reset. No slot switching.
    EFI_STATUS (EFIAPI *RequestOnce)(RA_MAC_PROTOCOL *Self, UINT64 Session);
};
#endif
