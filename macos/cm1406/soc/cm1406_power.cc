/* SPDX-License-Identifier: MIT */
#include "cm1406_power.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* Premiers mots des banques LVTS [THÉORIQUE : registres LVTSn_* à
 * revérifier dans lvts_thermal.c (seuils, unités, calibration e_data)]. */
enum { LVTS_REG0 = 0x00 };

namespace cm1406 {

bool CM1406Power::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    lvts0_md_ = IOMemoryDescriptor::withPhysicalAddress(kLvtsBase, kLvtsSize);
    lvts1_md_ = IOMemoryDescriptor::withPhysicalAddress(kLvts1Base, kLvtsSize);
    if (!lvts0_md_ || !lvts0_md_->prepare() || !lvts1_md_ || !lvts1_md_->prepare()) {
        IOLogError("CM1406Power: mapping LVTS échoué\n");
        return false;
    }
    IOMemoryMap *m0 = lvts0_md_->map();
    IOMemoryMap *m1 = lvts1_md_->map();
    if (!m0 || !m1) return false;
    lvts0_ = reinterpret_cast<volatile uint32_t *>(m0->getVirtualAddress());
    lvts1_ = reinterpret_cast<volatile uint32_t *>(m1->getVirtualAddress());
    if (!lvts0_ || !lvts1_) return false;

    lvts0_reg0_ = lvts0_[LVTS_REG0 / 4];
    lvts1_reg0_ = lvts1_[LVTS_REG0 / 4];
    IOLog("CM1406Power: SONDE lvts@0x%llx(SPI%u)=0x%08x lvts1@0x%llx(SPI%u)=0x%08x\n",
          (unsigned long long)kLvtsBase, kLvtsSpi, lvts0_reg0_,
          (unsigned long long)kLvts1Base, kLvts1Spi, lvts1_reg0_);
    IOLog("CM1406Power: températures non publiées (calibration phase 2) ; états PSCI dans CM1406Platform\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406Power::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406Power::applyThermalPolicy() {
    IOLogError("CM1406Power: applyThermalPolicy() non implémenté (phase 2)\n");
    return false;
}

}  // namespace cm1406
