/* SPDX-License-Identifier: MIT */
/*
 * Stage0 CM1406 — payload depthcharge (équivalent CM1406 du n1xboot.elf).
 *
 * depthcharge entre ici à EL2 avec x0 = FDT ChromeOS. Ce payload :
 *   1. initialise l'UART0 (0x11001000) — seule console fiable au départ ;
 *   2. mesure la plateforme : CurrentEL, ID_AA64PFR0/ISAR1 (PAC, FlagM...),
 *      CNTFRQ_EL0 (timer), mémoire et CPUs depuis le FDT, présence GICv3
 *      (GICD_CTR @0x0C000000) ;
 *   3. si un bundle CM1406 (kernelcache+ADT+boot_args) est collé après
 *      l'image et que son SHA-256 est valide : place les segments,
 *      programme boot_args, passe tous les CPUs en EL1 (HCR_EL2 VM=0,
 *      RW|APK|API comme le N1X) et saute à l'entrée XNU ;
 *   4. sinon : boucle WFI (le journal UART est le livrable de cette phase).
 *
 * [EXPÉRIMENTAL] Le chemin (3) n'a jamais été exécuté sur matériel à ce jour.
 * Le saut n'a lieu que si le bit0 des flags du bundle est posé
 * (mkpayload.py --allow-jump) ET que le SHA-256 du bundle est valide ;
 * sinon le payload reste une sonde (WFI). Voir try_bundle() ci-dessous.
 */
#include <stdint.h>
#include <stddef.h>
#include "uart.h"
#include "fdt_min.h"
#include "sha256.h"
#include "display.h"

#define CM1406_DRAM_BASE 0x40000000ull
#define CM1406_GICD_BASE 0x0C000000ull
#define CM1406_GICD_CTR_OFF 0x004u
#define CM1406_BUNDLE_MAGIC 0x31444c504d34334dull /* "CM34MPLD1" LE : C M 1 4 P L D 1 */

extern char __cm1406_image_end[];

struct cm1406_bundle_hdr {
    uint64_t magic;            /* CM1406_BUNDLE_MAGIC */
    uint64_t entry_offset;     /* offset d'entrée XNU depuis physBase (écrit par le patcher) */
    uint64_t phys_base;        /* DRAM base utilisée pour les vmaddr des segments */
    uint64_t kernelcache_off;  /* relatifs au début du bundle */
    uint64_t kernelcache_size;
    uint64_t adt_off;
    uint64_t adt_size;
    uint64_t boot_args_off;
    uint64_t boot_args_size;
    uint8_t sha256[32];        /* SHA-256 de (kernelcache || adt || boot_args) */
    uint32_t flags;            /* bit0 : saut XNU autorisé */
    uint32_t reserved0;
};

static inline uint64_t read64(const volatile uint8_t *p) {
    uint64_t v = 0;
    for (int i = 0; i < 8; i++) v |= (uint64_t)p[i] << (8 * i);
    return v;
}
static inline void dsb(void) { __asm__ volatile("dsb sy" ::: "memory"); }
static inline void isb(void) { __asm__ volatile("isb" ::: "memory"); }

static uint64_t sysreg(const char *name) {
    uint64_t v = 0;
    if (name[0] == 'P') { /* ID_AA64PFR0_EL1 */
        __asm__ volatile("mrs %0, ID_AA64PFR0_EL1" : "=r"(v));
    } else if (name[1] == 'S') { /* ID_AA64ISAR1_EL1 */
        __asm__ volatile("mrs %0, ID_AA64ISAR1_EL1" : "=r"(v));
    }
    return v;
}

static void log_kv_u64(const char *key, uint64_t v, int hex) {
    cm1406_uart_puts(key);
    cm1406_uart_puts("=");
    if (hex) cm1406_uart_hex64(v); else cm1406_uart_dec64(v);
    cm1406_uart_putc('\n');
}

static uint32_t current_el(void) {
    uint64_t v;
    __asm__ volatile("mrs %0, CurrentEL" : "=r"(v));
    return (uint32_t)((v >> 2) & 3);
}

/* --- Chargement des segments Mach-O du kernelcache (sous-ensemble) --- */
#define LC_SEGMENT_64 0x19u
#define MH_MAGIC_64 0xfeedfacfu

static int load_kernelcache(const uint8_t *kc, uint64_t kc_size, uint64_t phys_base) {
    if (kc_size < 32) return -1;
    uint32_t magic = (uint32_t)kc[0] | ((uint32_t)kc[1] << 8) | ((uint32_t)kc[2] << 16) | ((uint32_t)kc[3] << 24);
    if (magic != MH_MAGIC_64) return -2;
    uint32_t ncmds = (uint32_t)kc[16] | ((uint32_t)kc[17] << 8) | ((uint32_t)kc[18] << 16) | ((uint32_t)kc[19] << 24);
    uint64_t off = 32;
    int nseg = 0;
    for (uint32_t i = 0; i < ncmds; i++) {
        if (off + 8 > kc_size) break;
        uint32_t cmd = (uint32_t)read64(kc + off) & 0xFFFFFFFFu;
        uint32_t cmdsize = (uint32_t)(read64(kc + off) >> 32);
        if (cmdsize < 8) break;
        if (cmd == LC_SEGMENT_64 && off + 72 <= kc_size) {
            uint64_t vmaddr = read64(kc + off + 24);
            uint64_t vmsize = read64(kc + off + 32);
            uint64_t fileoff = read64(kc + off + 40);
            uint64_t filesize = read64(kc + off + 48);
            /* vmaddr du kernelcache VMAPPLE patche est déjà une adresse physique
             * (le patcher XNU réécrit les segments sur physBase). On ne copie
             * que la partie initialisée du fichier. */
            uint8_t *dst = (uint8_t *)(uintptr_t)vmaddr;
            const uint8_t *src = kc + fileoff;
            if (fileoff + filesize <= kc_size && vmaddr >= phys_base) {
                for (uint64_t j = 0; j < filesize; j++) dst[j] = src[j];
                for (uint64_t j = filesize; j < vmsize; j++) dst[j] = 0; /* BSS */
                nseg++;
            }
        }
        off += cmdsize;
    }
    return nseg > 0 ? 0 : -3;
}

/* Fallback EL2->EL1 générique (même convention que le N1X : VM=0, RW|APK|API). */
static void __attribute__((noreturn)) jump_el1(uint64_t entry, uint64_t x0_arg) {
    __asm__ volatile(
        "msr SPSR_EL2, %[spsr]\n"
        "msr ELR_EL2, %[elr]\n"
        "mov x0, %[x0]\n"
        "eret\n"
        :
        : [spsr] "r"((uint64_t)0x3c5), /* EL1h, DAIF masqués */
          [elr] "r"(entry), [x0] "r"(x0_arg)
        : "memory");
    __builtin_unreachable();
}

/* Fin de sonde : restaure l'écran (depthcharge l'éteint au handoff),
 * puis boucle WFI — le motif reste affiché, le journal UART continue. */
static void hang_after_display(void) {
    cm1406_display_restore();
    for (;;) { __asm__ volatile("wfi"); }
}

void cm1406_stage0_main(const void *fdt) {
    cm1406_uart_init();
    cm1406_uart_puts("\n=== CM1406 stage0 (MT8189/Tarkin) ===\n");
    log_kv_u64("current_el", current_el(), 1);

    uint64_t pfr0 = sysreg("PFR0");
    uint64_t isar1 = sysreg("ISAR1");
    log_kv_u64("id_aa64pfr0_el1", pfr0, 1);
    log_kv_u64("id_aa64isar1_el1", isar1, 1);
    /* Décodages utiles (ARM ARM) : PAC = ISAR1[28:25] != 0 ; FlagM = ISAR1[24:21] != 0 */
    log_kv_u64("feat_pac_present", ((isar1 >> 25) & 0xF) != 0, 1);
    log_kv_u64("feat_flagm_present", ((isar1 >> 21) & 0xF) != 0, 1);

    uint64_t cntfrq;
    __asm__ volatile("mrs %0, CNTFRQ_EL0" : "=r"(cntfrq));
    log_kv_u64("cntfrq_hz", cntfrq, 0);

    uint64_t mem_addr = 0, mem_size = 0;
    if (fdt && cm1406_fdt_memory(fdt, &mem_addr, &mem_size) == 0) {
        log_kv_u64("dram_base", mem_addr, 1);
        log_kv_u64("dram_size", mem_size, 1);
    } else {
        cm1406_uart_puts("dram=INCONNU (FDT absent ou /memory illisible)\n");
        mem_addr = CM1406_DRAM_BASE;
    }
    log_kv_u64("cpu_count_fdt", fdt ? cm1406_fdt_cpu_count(fdt) : 0, 0);

    volatile uint32_t *gicd_ctr = (volatile uint32_t *)(uintptr_t)(CM1406_GICD_BASE + CM1406_GICD_CTR_OFF);
    log_kv_u64("gicd_ctr", *gicd_ctr, 1);

    /* --- Bundle éventuel collé après l'image --- */
    const uint8_t *bundle = (const uint8_t *)(uintptr_t)((((uintptr_t)__cm1406_image_end) + 7) & ~(uintptr_t)7);
    uint64_t magic = read64(bundle);
    if (magic != CM1406_BUNDLE_MAGIC) {
        cm1406_uart_puts("bundle=ABSENT (phase sonde uniquement)\n");
        cm1406_uart_puts("stage0: WFI (fin de sonde)\n");
        hang_after_display();
    }
    struct cm1406_bundle_hdr hdr;
    const uint8_t *src = bundle;
    for (size_t i = 0; i < sizeof(hdr); i++) ((uint8_t *)&hdr)[i] = src[i];

    /* Vérification SHA-256 sur kernelcache || adt || boot_args */
    struct sha256_ctx ctx;
    uint8_t digest[32];
    sha256_init(&ctx);
    sha256_update(&ctx, bundle + hdr.kernelcache_off, (size_t)hdr.kernelcache_size);
    sha256_update(&ctx, bundle + hdr.adt_off, (size_t)hdr.adt_size);
    sha256_update(&ctx, bundle + hdr.boot_args_off, (size_t)hdr.boot_args_size);
    sha256_final(&ctx, digest);
    int sha_ok = 1;
    for (int i = 0; i < 32; i++) if (digest[i] != hdr.sha256[i]) sha_ok = 0;
    log_kv_u64("bundle_sha256_ok", (uint64_t)sha_ok, 1);
    if (!sha_ok) {
        cm1406_uart_puts("stage0: bundle rejeté (SHA-256 invalide), WFI\n");
        hang_after_display();
    }
    if (!(hdr.flags & 1u)) {
        cm1406_uart_puts("stage0: bundle valide mais saut XNU non activé (flags&1=0), WFI\n");
        hang_after_display();
    }

    cm1406_uart_puts("stage0: chargement des segments kernelcache...\n");
    uint64_t phys_base = hdr.phys_base ? hdr.phys_base : mem_addr;
    if (load_kernelcache(bundle + hdr.kernelcache_off, hdr.kernelcache_size, phys_base) != 0) {
        cm1406_uart_puts("stage0: échec chargement segments, WFI\n");
        hang_after_display();
    }
    dsb();
    isb();
    cm1406_display_restore();
    cm1406_uart_puts("stage0: saut EL1 -> XNU\n");

    /* Convention d'entrée du shim EL1 (voir macos/cm1406/xnu) :
     * x0 = adresse physique de boot_args (dans le bundle, déjà en RAM),
     * ELR = phys_base + entry_offset. boot_args.devtree_ptr doit pointer
     * sur l'ADT dans le même bundle (voir boot/fit/mkpayload.py). */
    uint64_t boot_args_phys = (uint64_t)(uintptr_t)(bundle + hdr.boot_args_off);
    jump_el1(phys_base + hdr.entry_offset, boot_args_phys);
}
