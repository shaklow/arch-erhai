/* SPDX-License-Identifier: BSD-2-Clause-Patent */
ENTRY(RouteColdEntry)
SECTIONS {
  . = 0;
  .text : { *(.text.entry) *(.text*) *(.rodata*) *(.data*) }
  .reject : { *(.bss*) *(.got*) *(.dynamic*) *(.eh_frame*) }
  .relocs : { *(.rela*) }
  ASSERT(SIZEOF(.relocs) == 0, "Cold router requires relocations")
  ASSERT(SIZEOF(.reject) == 0, "Cold router has a runtime section")
  ASSERT(SIZEOF(.text) <= 65536, "Cold router no longer fits its bounded span")
  /DISCARD/ : { *(.comment) *(.note*) *(.llvm_addrsig) }
}
