/* SPDX-License-Identifier: MIT */
#include "cm1406_dp.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* En-tête du bloc DP-TX (mtk_dp.c, GPL-2.0 cité) [THÉORIQUE] : noms
 * neutres tant que les offsets DP_TX_* n'ont pas été revérifiés. */
enum { DP_REG0 = 0x00, DP_REG1 = 0x04 };

namespace cm1406 {

bool CM1406DP::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    md_ = IOMemoryDescriptor::withPhysicalAddress(kDpTxBase, kDpTxSize);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406DP: mapping DP-TX échoué\n"); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;

    reg0_ = regs_[DP_REG0 / 4];
    reg1_ = regs_[DP_REG1 / 4];
    IOLog("CM1406DP: SONDE DP-TX@0x%llx SPI%u reg0=0x%08x reg1=0x%08x\n",
          (unsigned long long)kDpTxBase, kDpTxSpi, reg0_, reg1_);
    IOLog("CM1406DP: lien non entraîné (phase 2) — sortie USB-C DP muette tant que non câblée\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406DP::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406DP::linkTrain() {
    /* Link training réel (AUX DPCD, réglage swing/pre-emphasis, verrouillage
     * horloge DP) dérivé de mtk_dp.c — à revérifier ligne à ligne avant
     * activation. Échec explicite plutôt qu'une séquence devinée. */
    IOLogError("CM1406DP: linkTrain() non implémenté (phase 2)\n");
    return false;
}

}  // namespace cm1406
