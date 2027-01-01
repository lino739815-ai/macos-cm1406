/* SPDX-License-Identifier: MIT */
/* CM1406GCE — GCE/CMDQ MT8189 (gce@1e980000, SPI 290) : SONDE.
 *
 * Le GCE exécute les listes de commandes qui enchaînent les blocs du
 * pipeline d'affichage (les nœuds disp-* portent des « gce-client-reg »
 * et « gce-events » dans le DTS : mutex, rdma, color, dither...).
 * Adresses [DÉMONTRÉ mt8189.dtsi] : gce@1E980000/0x4000 + gce_m@1E990000.
 *
 * Offsets dérivés du pilote CMDQ Linux (drivers/soc/mediatek/
 * mtk-cmdq-helper.c, GPL-2.0 cité) [THÉORIQUE] : sonde lecture seule.
 * Aucune commande n'est soumise — submitCommandBuffer() refuse
 * explicitement (phase 2, avec CM1406MDP). */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_regs.h"

namespace cm1406 {

class CM1406GCE : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t reg0() const { return reg0_; }
    bool submitCommandBuffer(const void *commands, uint32_t size);  /* phase 2 : refus explicite */
private:
    IOMemoryDescriptor *md_ = nullptr;
    volatile uint32_t *regs_ = nullptr;
    uint32_t reg0_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
