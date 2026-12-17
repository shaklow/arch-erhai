/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Position-independent arm64 entry. Only x0..x3/SP/DAIF are ABL's ABI.
 * The original pinned dispatcher remains at Image +64. */
#include "ColdLayout.h"
.section .text.entry,"ax",%progbits
.global RouteColdEntry
.type RouteColdEntry,%function
RouteColdEntry:
    mov x19, x0
    mov x20, x1
    mov x21, x2
    mov x22, x3
    mov x23, sp
    mrs x24, daif
    msr daifset, #15
    adr x25, RouteColdEntry
    ldr x26, =RA_COLD_OFFSET
    sub x25, x25, x26
    adr x9, cold_stack_end
    mov sp, x9
    mov x1, x25
    bl RouteChooseCold
    cbz x0, 1f
    mov x16, x0
    b 2f
1:  add x16, x25, #64
2:  mov sp, x23
    mov x0, x19
    mov x1, x20
    mov x2, x21
    mov x3, x22
    msr daif, x24
    isb
    br x16
    .ltorg
.size RouteColdEntry, .-RouteColdEntry
.balign 16
cold_stack:
.zero 8192
cold_stack_end:
.section .note.GNU-stack,"",%progbits
