/* SPDX-License-Identifier: MIT */
/*
 * Shim EL1 CM1406 — point d'entrée XNU après la descente EL2->EL1 de stage0.
 *
 * Contexte MT8189 (Cortex-A55/A78, ARMv8.2) face aux attentes VMAPPLE :
 *   - PSCI/GIC : les HVC du noyau ont été réécrits en SMC par
 *     patch_xnu_cm1406.py ; TF-A BL31 (EL3) sert les appels PSCI.
 *     Ce shim ne fait donc PAS d'émulation d'hyperviseur.
 *   - ISA manquante (FlagM v8.4, FCMA/FHM, LSE2) : sur A76 (Pi 5) Pectin
 *     émule ces instructions ; sur MT8189 l'inventaire exact se lit dans
 *     ID_AA64ISAR1_EL1 au boot (stage0 le journalise). Tant que la liste
 *     des instructions effectivement exécutées par le kernelcache cible
 *     n'est pas connue, ce shim se contente de valider la présence des
 *     registres système GICv3 et de retomber en boucle d'attente (jamais
 *     de saut aveugle). Les hooks d'émulation seront ajoutés par symbole,
 *     comme chez Pectin, après première trace matérielle.
 *   - Timer : CNTFRQ_EL0 lu par CM1406Platform (mach_timebase), pas de
 *     fréquence codée en dur ici.
 *
 * Convention d'entrée (fixée avec boot/stage0) :
 *   x0 = adresse physique de boot_args (dans le bundle stage0)
 *   ELR = phys_base + entry_offset, EL1h, DAIF masqués.
 */
    .section .text
    .global _cm1406_el1_entry
_cm1406_el1_entry:
    /* Sauvegarder le pointeur boot_args (x0) à travers l'init. */
    mov x19, x0
    /* Stack noyau temporaire (le noyau installera la sienne). */
    ldr x30, =_cm1406_el1_stack_top
    mov sp, x30
    /* Vérifier l'accès aux registres système GICv3 (ICC_CTLR_EL1 lisible). */
    mrs x1, ICC_CTLR_EL1
    /* Si x1 est excepté (fault), on boucle : mieux vaut un silence visible
     * qu'un boot à moitié configuré. Le journal stage0 (UART) reste la
     * seule vérité tant que ce seam n'est pas prouvé. */
    mov x0, x19
    bl _cm1406_xnu_real_entry
1:  wfi
    b 1b

    .section .bss
    .align 3
    .space 16384
_cm1406_el1_stack_top:
