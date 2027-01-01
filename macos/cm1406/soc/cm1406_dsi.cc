/* SPDX-License-Identifier: MIT */
#include "cm1406_dsi.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* Registres DSI MediaTek (mtk_dsi.c, GPL-2.0 cité) [THÉORIQUE pour ce SKU :
 * lus en sonde, noms à revérifier ligne à ligne avant toute écriture]. */
enum { DSI_CON_CTRL = 0x10, DSI_MODE_CTRL = 0x14 };

namespace cm1406 {

bool CM1406DSI::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    md_ = IOMemoryDescriptor::withPhysicalAddress(kDsi0Base, kDsi0Size);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406DSI: mapping DSI0 échoué\n"); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;

    con_ctrl_ = regs_[DSI_CON_CTRL / 4];
    mode_ctrl_ = regs_[DSI_MODE_CTRL / 4];
    IOLog("CM1406DSI: SONDE DSI0@0x%llx SPI%u CON_CTRL=0x%08x MODE_CTRL=0x%08x (%u voies)\n",
          (unsigned long long)kDsi0Base, kDsi0Spi, con_ctrl_, mode_ctrl_, kLanes);
    IOLog("CM1406DSI: mode vidéo non programmé (phase 2) — chemin HDMI muet tant que non câblé\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406DSI::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406DSI::programVideoMode() {
    /* Programmation réelle : séquence DSI (CON_CTRL, PSCTRL, timings
     * VSA/VBP/VFP/HSA..., démarrage horloges/PHY mipi_tx_config0) dérivée
     * de mtk_dsi.c — à revérifier ligne à ligne avant activation. Échec
     * explicite plutôt qu'une écriture devinée. */
    IOLogError("CM1406DSI: programVideoMode() non implémenté (phase 2)\n");
    return false;
}

}  // namespace cm1406
