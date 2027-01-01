/* SPDX-License-Identifier: MIT */
#include "cm1406_mdp.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* Premiers registres des blocs (mtk_disp_ovl.c / mtk_disp_rdma.c,
 * GPL-2.0 cités) [THÉORIQUE] : lus en sonde, à revérifier avant écriture. */
enum { OVL_REG0 = 0x00, RDMA_REG0 = 0x00, MUTEX_REG0 = 0x00 };

namespace cm1406 {

bool CM1406MDP::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    ovl_md_ = IOMemoryDescriptor::withPhysicalAddress(kDispOvl0Base, kDispCompSize);
    rdma_md_ = IOMemoryDescriptor::withPhysicalAddress(kDispRdma0Base, kDispCompSize);
    mutex_md_ = IOMemoryDescriptor::withPhysicalAddress(kDispMutexBase, kDispCompSize);
    if (!ovl_md_ || !ovl_md_->prepare() || !rdma_md_ || !rdma_md_->prepare()
        || !mutex_md_ || !mutex_md_->prepare()) {
        IOLogError("CM1406MDP: mapping ovl0/rdma0/mutex échoué\n");
        return false;
    }
    IOMemoryMap *om = ovl_md_->map();
    IOMemoryMap *rm = rdma_md_->map();
    IOMemoryMap *mm = mutex_md_->map();
    if (!om || !rm || !mm) return false;
    ovl_ = reinterpret_cast<volatile uint32_t *>(om->getVirtualAddress());
    rdma_ = reinterpret_cast<volatile uint32_t *>(rm->getVirtualAddress());
    mutex_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!ovl_ || !rdma_ || !mutex_) return false;

    ovl_con_ = ovl_[OVL_REG0 / 4];
    rdma_int_enable_ = rdma_[RDMA_REG0 / 4];
    mutex_reg0_ = mutex_[MUTEX_REG0 / 4];
    IOLog("CM1406MDP: SONDE ovl0@0x%llx(SPI%u)=0x%08x rdma0@0x%llx(SPI%u)=0x%08x mutex@0x%llx(SPI%u)=0x%08x\n",
          (unsigned long long)kDispOvl0Base, kDispOvl0Spi, ovl_con_,
          (unsigned long long)kDispRdma0Base, kDispRdma0Spi, rdma_int_enable_,
          (unsigned long long)kDispMutexBase, kDispMutexSpi, mutex_reg0_);
    IOLog("CM1406MDP: aucun scanout programmé (phase 2) — l'écran reste celui hérité de depthcharge\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406MDP::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406MDP::configureScanout(uint64_t /*base*/, uint32_t /*width*/, uint32_t /*height*/) {
    /* Configuration réelle : chemin mutex (MUTEX_EN/MOD), couches OVL
     * (adresses SRC, pitch, format), fenêtre RDMA (SIZE_CON) — séquence
     * mtk_drm_ddp_comp/mtk_disp_ovl/mtk_disp_rdma à revérifier ligne à
     * ligne, géométrie EDID de CM1406Display requise. Échec explicite. */
    IOLogError("CM1406MDP: configureScanout() non implémenté (phase 2)\n");
    return false;
}

}  // namespace cm1406
