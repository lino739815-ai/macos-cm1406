/* SPDX-License-Identifier: MIT */
/* Point d'entrée stage0 CM1406 — POSITION-INDÉPENDANT.
 *
 * depthcharge ne charge PAS le payload à une adresse fixe : boot_arm_linux
 * copie l'Image arm64 dans un slot KASLR quelconque (aligné 2 Mio) puis
 * saute à l'offset 0 de l'image (en-tête, dont code0 branche ici à +64).
 * x0 = FDT depthcharge, x1..x3 = 0 (protocole arm64).
 *
 * L'image est donc liée à la base 0 et compilée -fpic. Ce stub calcule le
 * delta runtime (adresse d'exécution de _start, VMA liée 0, moins les 64
 * octets d'en-tête) et corrige les pointeurs absolus du GOT et de
 * .data.rel.ro avant de poser la pile et d'entrer en C. Tout le reste du
 * code accède aux données en PC-relatif (adrp), sans correctif.
 */
    .section .text.entry
    .global _start
_start:
    msr daifset, #0xf          /* masquer les IRQ pendant l'init */
    mov x19, x0                /* sauver le FDT */
    adr x20, _start            /* adresse runtime de _start */
    sub x20, x20, #64          /* delta = base runtime de l'image */
    /* correctif du GOT */
    adrp x23, __got_start
    add x23, x23, :lo12:__got_start
    adrp x24, __got_end
    add x24, x24, :lo12:__got_end
1:  cmp x23, x24
    b.hs 2f
    ldr x22, [x23]
    add x22, x22, x20
    str x22, [x23]
    add x23, x23, #8
    b 1b
2:  /* correctif de .data.rel.ro (pointeurs en tables const) */
    adrp x23, __relro_start
    add x23, x23, :lo12:__relro_start
    adrp x24, __relro_end
    add x24, x24, :lo12:__relro_end
3:  cmp x23, x24
    b.hs 4f
    ldr x22, [x23]
    add x22, x22, x20
    str x22, [x23]
    add x23, x23, #8
    b 3b
4:  adrp x30, __stack_top
    add x30, x30, :lo12:__stack_top
    mov sp, x30
    mov x0, x19                /* x0 = FDT depthcharge */
    bl cm1406_stage0_main      /* ne doit jamais revenir */
1:  wfi
    b 1b

    .section .bss
    .align 12
    .space 16384
__stack_top:
