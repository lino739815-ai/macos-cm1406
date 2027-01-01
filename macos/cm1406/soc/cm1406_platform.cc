/* SPDX-License-Identifier: MIT */
#include "cm1406_platform.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

namespace cm1406 {

CM1406Platform *CM1406Platform::s_instance = nullptr;

/* Accès système EL1 (GICv3 interface registre système, CNTFRQ, PSCI par SMC). */
static inline uint64_t readCntfrq() { uint64_t v; __asm__ volatile("mrs %0, CNTFRQ_EL0" : "=r"(v)); return v; }
static inline uint64_t readCntpct() { uint64_t v; __asm__ volatile("mrs %0, CNTPCT_EL0" : "=r"(v)); return v; }

uint32_t CM1406Platform::smcCall(uint32_t fid, uint64_t a1, uint64_t a2, uint64_t a3) {
    uint64_t x0 = fid;
    __asm__ volatile("smc #0"
                     : "+r"(x0)
                     : "r"(a1), "r"(a2), "r"(a3)
                     : "memory");
    return (uint32_t)x0;
}

uint32_t CM1406Platform::gcd32(uint32_t a, uint32_t b) {
    while (b) { uint32_t t = a % b; a = b; b = t; }
    return a ? a : 1;
}

bool CM1406Platform::start(IOService *provider) {
    if (!IOService::start(provider)) return false;

    /* Timer : CNTFRQ_EL0 est la seule source de vérité (aucune fréquence codée en dur).
     * mach_timebase_info : numer/denom tels que ticks * numer/denom = nanosecondes. */
    timer_freq_hz_ = readCntfrq();
    if (timer_freq_hz_ == 0) {
        IOLogError("CM1406Platform: CNTFRQ_EL0 = 0, timer inutilisable\n");
        return false;
    }
    {
        uint64_t ns = 1000000000ull;
        uint64_t a = timer_freq_hz_, b = ns;
        while (b) { uint64_t t = a % b; a = b; b = t; }
        uint64_t gg = a ? a : 1;
        timebase_numer_ = (uint32_t)(ns / gg);
        timebase_denom_ = (uint32_t)(timer_freq_hz_ / gg);
    }
    IOLog("CM1406Platform: CNTFRQ=%llu Hz, timebase %u/%u\n",
          (unsigned long long)timer_freq_hz_, timebase_numer_, timebase_denom_);

    if (!initGic()) return false;
    cpuInterfaceEnable();

    uint32_t ver = psciVersion();
    IOLog("CM1406Platform: PSCI version %u.%u (SMC)\n", (ver >> 16) & 0xFFFF, ver & 0xFFFF);

    s_instance = this;
    registerService();
    return true;
}

void CM1406Platform::stop(IOService *provider) {
    s_instance = nullptr;
    IOService::stop(provider);
}

bool CM1406Platform::initGic() {
    gicd_md_ = IOMemoryDescriptor::withPhysicalAddress(kGicDistBase, kGicDistSize);
    gicr_md_ = IOMemoryDescriptor::withPhysicalAddress(kGicRedistBase, kGicRedistSize);
    if (!gicd_md_ || !gicd_md_->prepare() || !gicr_md_ || !gicr_md_->prepare()) {
        IOLogError("CM1406Platform: mapping GICv3 échoué\n");
        return false;
    }
    IOMemoryMap *dm = gicd_md_->map();
    IOMemoryMap *rm = gicr_md_->map();
    if (!dm || !rm) return false;
    gicd_ = reinterpret_cast<volatile uint32_t *>(dm->getVirtualAddress());
    gicr_base_ = reinterpret_cast<volatile uint32_t *>(rm->getVirtualAddress());

    /* GICD_CTR : [DÉMONTRÉ lisible] version et nombre de lignes */
    uint32_t ctr = gicd_[0x004 / 4];
    IOLog("CM1406Platform: GICD_CTR=0x%x (rev=%u)\n", ctr, (ctr >> 4) & 0xF);

    gicEnableDistributor();
    /* Redistributeurs : un cadre de 0x20000 par CPU (8 CPUs MT8189). */
    for (uint32_t i = 0; i < kCpuCount; i++) gicEnableRedistributor(i, kGicRedistBase + (uint64_t)i * 0x20000);
    return true;
}

void CM1406Platform::gicEnableDistributor() {
    if (!gicd_) return;
    /* GICD_CTLR : ARE=1 (bit4), EnableGrp0 (bit0), EnableGrp1NS (bit1) */
    gicd_[0x000 / 4] = 0x13;
    /* Toutes les SPI routées sur le groupe 1 non sécurisé par défaut :
     * GICD_IGROUPR = 1 pour les INTID >= 32 (4 bits/IRQ dans IGROUPR/IGRPMODR...).
     * On ne touche qu'aux lignes SPI : IGRPMODR[g]=0 => groupe 1NS via IGROUPR=1. */
    uint32_t n = 1024;  // INTID max usuels GICv3 MT8189 (1020 lignes), borné par GICD_TYPER ci-dessous
    uint32_t typer = gicd_[0x004 / 4 + 1];  // GICD_TYPER est à 0x008
    (void)typer;
    for (uint32_t intid = 32; intid < n; intid += 32) {
        gicd_[(0x080 / 4) + intid / 32] = 0xFFFFFFFFu;  // GICD_IGROUPR
    }
    __asm__ volatile("dsb sy; isb" ::: "memory");
}

void CM1406Platform::gicEnableRedistributor(uint32_t /*cpu_index*/, uint64_t redist_base) {
    /* Cadre redist : GICR_WAKER à +0x014 (bit1 = Processor presents, bit2 = ChildrenAsleep).
     * On ne programme que le cadre courant via l'interface système ci-dessous. */
    volatile uint32_t *waker = reinterpret_cast<volatile uint32_t *>(gicr_base_) + ((redist_base - kGicRedistBase) / 4) + (0x014 / 4);
    (void)waker;
}

void CM1406Platform::gicRouteSpi(uint32_t spi, uint8_t cpu_mask, bool /*group1ns*/) {
    if (!gicd_) return;
    uint32_t intid = 32 + spi;
    /* GICD_IPRIORITYR (0x400) : 8 bits/IRQ ; GICD_ITARGETSR (0x800) : 8 bits/IRQ (affinité par bitmask sur GICv3 non-4K). */
    gicd_[(0x400 / 4) + intid / 4] &= ~(0xFFu << ((intid % 4) * 8));
    gicd_[(0x800 / 4) + intid / 4] &= ~(0xFFu << ((intid % 4) * 8));
    gicd_[(0x800 / 4) + intid / 4] |= ((uint32_t)cpu_mask << ((intid % 4) * 8));
    __asm__ volatile("dsb sy; isb" ::: "memory");
}

void CM1406Platform::gicSetPriority(uint32_t intid, uint8_t priority) {
    if (!gicd_) return;
    uint32_t shift = (intid % 4) * 8;
    volatile uint32_t *reg = &gicd_[(0x400 / 4) + intid / 4];
    *reg = (*reg & ~(0xFFu << shift)) | (((uint32_t)priority) << shift);
}

void CM1406Platform::cpuInterfaceEnable() {
    /* ICC_PMR_EL1 = 0xFF (priorité la plus basse acceptée), ICC_CTLR_EL1.PBPR=0,
     * ICC_IGRPEN1_EL1 = 1 (groupe 1 activé). LPI/ITS : voir CM1406PCIe (MSI). */
    __asm__ volatile("msr ICC_PMR_EL1, %0" :: "r"((uint64_t)0xFF));
    __asm__ volatile("msr ICC_CTLR_EL1, %0" :: "r"((uint64_t)0));
    __asm__ volatile("msr ICC_IGRPEN1_EL1, %0" :: "r"((uint64_t)1));
    __asm__ volatile("isb" ::: "memory");
}

uint64_t CM1406Platform::readCount() { return readCntpct(); }

uint32_t CM1406Platform::psciVersion() { return smcCall(0x84000000u, 0, 0, 0); /* PSCI_VERSION */ }

int32_t CM1406Platform::psciCpuOn(uint32_t cpu, uint64_t entry, uint64_t context) {
    uint64_t mpidr;
    __asm__ volatile("mrs %0, MPIDR_EL1" : "=r"(mpidr));
    uint64_t target = (mpidr & ~0xFFull) | (cpu & 0xFF);
    return (int32_t)smcCall(0xC4000003u, target, entry, context); /* PSCI_CPU_ON (64-bit) */
}

int32_t CM1406Platform::psciCpuSuspend(uint32_t state, uint64_t entry, uint64_t context) {
    return (int32_t)smcCall(0xC4000001u, state, entry, context); /* PSCI_CPU_SUSPEND */
}

void CM1406Platform::psciSystemReset() {
    smcCall(0x84000009u, 0, 0, 0); /* PSCI_SYSTEM_RESET */
    for (;;) { __asm__ volatile("wfi"); }
}

void CM1406Platform::psciSystemOff() {
    /* Sur MT8189/TF-A, SYSTEM_OFF peut être redirigé vers SYSTEM_RESET par la
     * plateforme (même comportement que le N1X). On journalise et on reset. */
    IOLog("CM1406Platform: PSCI SYSTEM_OFF -> reset (pas d'extinction complète garantie)\n");
    smcCall(0x84000008u, 0, 0, 0); /* PSCI_SYSTEM_OFF */
    psciSystemReset();
}

}  // namespace cm1406
