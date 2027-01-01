/* SPDX-License-Identifier: MIT */
#include "cm1406_iommu.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* Premiers mots des blocs MM-IOMMU / SMI-common [THÉORIQUE : noms exacts
 * à revérifier dans mtk_iommu.c / mtk_smi.c avant toute écriture]. */
enum { IOMMU_REG0 = 0x00, SMI_REG0 = 0x00 };

namespace cm1406 {

bool CM1406IOMMU::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    mm_md_ = IOMemoryDescriptor::withPhysicalAddress(kMmIommuBase, kMmIommuSize);
    smi_md_ = IOMemoryDescriptor::withPhysicalAddress(kSmiCommon0Base, kSmiCommonSize);
    if (!mm_md_ || !mm_md_->prepare() || !smi_md_ || !smi_md_->prepare()) {
        IOLogError("CM1406IOMMU: mapping mm_iommu/smi-common échoué\n");
        return false;
    }
    IOMemoryMap *mmm = mm_md_->map();
    IOMemoryMap *smm = smi_md_->map();
    if (!mmm || !smm) return false;
    mm_ = reinterpret_cast<volatile uint32_t *>(mmm->getVirtualAddress());
    smi_ = reinterpret_cast<volatile uint32_t *>(smm->getVirtualAddress());
    if (!mm_ || !smi_) return false;

    mm_reg0_ = mm_[IOMMU_REG0 / 4];
    smi_reg0_ = smi_[SMI_REG0 / 4];
    IOLog("CM1406IOMMU: SONDE mm_iommu@0x%llx(SPI%u..)=0x%08x smi-common0@0x%llx=0x%08x\n",
          (unsigned long long)kMmIommuBase, kMmIommuSpi0, mm_reg0_,
          (unsigned long long)kSmiCommon0Base, smi_reg0_);
    IOLog("CM1406IOMMU: aucune traduction configurée (phase 2, verrou V3) — DMA affichage/GPU toujours muet\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406IOMMU::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406IOMMU::configureLarbPort(uint32_t /*larb*/, uint32_t /*port*/) {
    /* Programmation réelle : tables de pages M4U (grains 4 KiB/16 KiB/64 KiB
     * du DTS), LARB SMI associés au pipeline — séquence mtk_iommu/mtk_smi
     * à revérifier ligne à ligne. Échec explicite plutôt qu'un DMA deviné. */
    IOLogError("CM1406IOMMU: configureLarbPort() non implémenté (phase 2, verrou V3)\n");
    return false;
}

}  // namespace cm1406
