OUTPUT_ARCH(riscv)
ENTRY(_start)
/* 256 KiB RAM, all in the image, zeros too; and 16 KiB that starts as zeros and that APF can't reach: its last 4 KiB are the stack. */
MEMORY { RAM (rwx) : ORIGIN = 0, LENGTH = 0x40000
         HIGH (rw) : ORIGIN = 0x40000, LENGTH = 0x3000 }
SECTIONS { .text : { *(.init) *(.text*) *(.rodata*) *(.srodata*) *(.data*) *(.sdata*) *(.sbss*) *(.bss*) *(COMMON) } > RAM
           .high (NOLOAD) : { *(.high*) } > HIGH
           /DISCARD/ : { *(.comment) *(.riscv.attributes) *(.note*) } }
