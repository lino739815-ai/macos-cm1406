/* SPDX-License-Identifier: MIT */
/* CM1406UFS — hôte UFS MT8189 (ufshci@112b0000) : SONDE.
 *
 * Le DTS pose « status = disabled » sur l'UFShci pour Tarkin (qui boote
 * sur eMMC) : ce pilote sonde l'IP (mapping + registre VER à +0x00,
 * définition standard UFSHCI/JEDEC [THÉORIQUE pour ce SKU]) et
 * journalise son état. Aucune initialisation UFS n'est tentée. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_regs.h"

namespace cm1406 {

class CM1406UFS : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t version() const { return ver_; }
    bool initController();  /* phase 2 : refus explicite (DTS disabled de toute façon) */
private:
    IOMemoryDescriptor *md_ = nullptr;
    volatile uint32_t *regs_ = nullptr;
    uint32_t ver_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
