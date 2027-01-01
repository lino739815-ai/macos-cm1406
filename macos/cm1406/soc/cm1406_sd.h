/* SPDX-License-Identifier: MIT */
/* CM1406SD — contrôleur SD MSDC1 MT8189 (mmc1@11240000) : SONDE.
 *
 * Même IP MSDC que l'eMMC interne (mmc0), mais le DTS Tarkin pose
 * « status = disabled » sur mmc1 : le matériel n'est pas utilisé sur
 * cette carte. Ce pilote sonde donc l'IP (mapping + lecture reg0
 * [THÉORIQUE, famille MSDC]) et journalise son état désactivé.
 * Aucune carte n'est initialisée. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_regs.h"

namespace cm1406 {

class CM1406SD : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t reg0() const { return reg0_; }
    bool initCard();  /* phase 2 : refus explicite (DTS disabled de toute façon) */
private:
    IOMemoryDescriptor *md_ = nullptr;
    volatile uint32_t *regs_ = nullptr;
    uint32_t reg0_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
