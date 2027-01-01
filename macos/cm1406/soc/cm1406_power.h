/* SPDX-License-Identifier: MIT */
/* CM1406Power — capteurs thermiques LVTS MT8189 : SONDE.
 *
 * Composant « power_thermal » de la matrice : zones thermiques LVTS
 * (lvts@10315000 + banque 0x10316000, SPI 218/219, #thermal-sensor-cells
 * <1>, calibration nvmem e_data1/e_data2 dans le DTS [DÉMONTRÉ]).
 * Les états CPU/PSCI, eux, restent dans CM1406Platform.
 *
 * Offsets dérivés du pilote Linux drivers/thermal/mediatek/lvts_thermal.c
 * (GPL-2.0 cité) [THÉORIQUE] : sonde lecture seule des premiers mots.
 * Aucune température n'est publiée (conversion/calibration phase 2) et
 * aucune politique thermique n'est appliquée. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_regs.h"

namespace cm1406 {

class CM1406Power : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t lvts0Reg0() const { return lvts0_reg0_; }
    uint32_t lvts1Reg0() const { return lvts1_reg0_; }
    bool applyThermalPolicy();  /* phase 2 : refus explicite */
private:
    IOMemoryDescriptor *lvts0_md_ = nullptr;
    IOMemoryDescriptor *lvts1_md_ = nullptr;
    volatile uint32_t *lvts0_ = nullptr;
    volatile uint32_t *lvts1_ = nullptr;
    uint32_t lvts0_reg0_ = 0;
    uint32_t lvts1_reg0_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
