/* SPDX-License-Identifier: MIT */
#include "cm1406_gce.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* Premier mot du bloc GCE [THÉORIQUE : noms exacts (GCE_CTRL...) à
 * revérifier dans mtk-cmdq-helper.c avant toute écriture]. */
enum { GCE_REG0 = 0x00 };

namespace cm1406 {

bool CM1406GCE::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    md_ = IOMemoryDescriptor::withPhysicalAddress(kGceBase, kGceSize);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406GCE: mapping GCE échoué\n"); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;

    reg0_ = regs_[GCE_REG0 / 4];
    IOLog("CM1406GCE: SONDE gce@0x%llx SPI%u reg0=0x%08x (clients disp-* via gce-client-reg DTS)\n",
          (unsigned long long)kGceBase, kGceSpi, reg0_);
    IOLog("CM1406GCE: aucune commande soumise (phase 2) — le mutex d'affichage n'est pas déclenché par CMDQ\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406GCE::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406GCE::submitCommandBuffer(const void * /*commands*/, uint32_t /*size*/) {
    /* Soumission réelle : allocation du thread CMDQ, paquets GPR/CTL,
     * événement de fin de trame — séquence cmdq-helper à revérifier
     * ligne à ligne. Échec explicite plutôt qu'un envoi deviné. */
    IOLogError("CM1406GCE: submitCommandBuffer() non implémenté (phase 2)\n");
    return false;
}

}  // namespace cm1406
