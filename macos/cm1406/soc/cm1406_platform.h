/* SPDX-License-Identifier: MIT */
/* CM1406Platform — GICv3, timer système et PSCI pour MT8189/Tarkin.
 * Équivalent, côté CM1406, du rôle de N1XPlatform (GICv3/v4.1, timer 1 GHz)
 * et de la partie "gic" du shim Pectin. Registres : spec GICv3 (ARM IHI 0069)
 * + carte DTS (voir cm1406_regs.h). */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>

namespace cm1406 {

class CM1406Platform : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;

    /* --- GICv3 --- */
    bool initGic();
    void gicEnableDistributor();
    void gicEnableRedistributor(uint32_t cpu_index, uint64_t redist_base);
    void gicRouteSpi(uint32_t spi, uint8_t cpu_mask, bool group1ns);
    void gicSetPriority(uint32_t intid, uint8_t priority);
    void cpuInterfaceEnable();  // ICC_PMR_EL1, ICC_CTLR_EL1, ICC_IGRPEN1_EL1

    /* --- Timer --- */
    uint64_t timerFrequency() const { return timer_freq_hz_; }
    uint32_t machNumerator() const { return timebase_numer_; }
    uint32_t machDenominator() const { return timebase_denom_; }
    uint64_t readCount();

    /* --- PSCI (SMC) --- */
    uint32_t psciVersion();
    int32_t psciCpuOn(uint32_t cpu, uint64_t entry, uint64_t context);
    int32_t psciCpuSuspend(uint32_t state, uint64_t entry, uint64_t context);
    void psciSystemReset();
    void psciSystemOff();  // MT8189 : SYSTEM_OFF redirigé reset (comportement TF-A à confirmer)

    static CM1406Platform *instance() { return s_instance; }

private:
    volatile uint32_t *gicd_ = nullptr;      // distributor
    volatile uint32_t *gicr_base_ = nullptr; // redistributor (par pas de 0x20000)
    IOMemoryDescriptor *gicd_md_ = nullptr;
    IOMemoryDescriptor *gicr_md_ = nullptr;
    uint64_t timer_freq_hz_ = 0;
    uint32_t timebase_numer_ = 1;
    uint32_t timebase_denom_ = 1;

    static CM1406Platform *s_instance;
    static uint32_t smcCall(uint32_t fid, uint64_t a1, uint64_t a2, uint64_t a3);
    static uint32_t gcd32(uint32_t a, uint32_t b);
};

}  // namespace cm1406
