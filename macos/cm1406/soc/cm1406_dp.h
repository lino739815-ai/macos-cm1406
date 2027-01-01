/* SPDX-License-Identifier: MIT */
/* CM1406DP — émetteur DisplayPort MT8189 (dp-tx@11b60000, SPI 199) : SONDE.
 *
 * C'est le chemin DP ALT-MODE du connecteur USB-C (domaine d'alimentation
 * MT8189_POWER_DOMAIN_DP_TX, PHY associée 0x11c10000 dans le DTS).
 * Les offsets exacts des registres DP_TX (drivers/gpu/drm/mediatek/
 * mtk_dp.c, GPL-2.0 cité) ne sont PAS revérifiés ligne à ligne à ce jour :
 * la sonde relit les deux premiers mots du bloc et les journalise sous
 * des noms neutres (reg0/reg1) [THÉORIQUE]. L'entraînement de lien
 * (link training) et l'AUX ne sont pas implémentés — échec explicite. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>

namespace cm1406 {

class CM1406DP : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t reg0() const { return reg0_; }
    uint32_t reg1() const { return reg1_; }
    bool linkTrain();  /* phase 2 : échec explicite, voir .cc */
private:
    IOMemoryDescriptor *md_ = nullptr;
    volatile uint32_t *regs_ = nullptr;
    uint32_t reg0_ = 0;
    uint32_t reg1_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
