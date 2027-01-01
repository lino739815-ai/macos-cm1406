/* SPDX-License-Identifier: MIT */
/* Point d'entrée stage0 CM1406.
 * depthcharge (via TF-A BL31) entre dans le payload ARM64 à EL2,
 * x0 = adresse physique du FDT fourni par depthcharge, x1..x3 = 0.
 * On met en place une pile, on passe en C, et on ne redescend vers
 * EL1 que dans cm1406_stage0_main() une fois le bundle validé.
 */
    .section .text.entry
    .global _start
_start:
    msr daifset, #0xf          /* masquer les IRQ pendant l'init */
    ldr x30, =__stack_top
    mov sp, x30
    mov x0, x0                /* x0 = FDT depthcharge */
    bl cm1406_stage0_main     /* ne doit jamais revenir */
1:  wfi
    b 1b

    .section .bss
    .align 12
    .space 16384
__stack_top:
