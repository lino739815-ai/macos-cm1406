/* SPDX-License-Identifier: MIT */
/* CM1406IOMMU — SMI/M4U multimédia MT8189 (mm_iommu@1e802000) : SONDE.
 *
 * C'est le IOMMU qui traduit les accès DMA du pipeline d'affichage
 * (OVL/RDMA portent des « iommus = <&mm_iommu ...> » dans le DTS) et,
 * à terme, du GPU : c'est le cœur du verrou V3 (DMA avec pages 16 KiB
 * sur SMI/M4U, voir docs/FEASIBILITY.md). Blocs [DÉMONTRÉ mt8189.dtsi] :
 * mm_iommu 0x1E802000/0x5000 (SPI 278-282) + smi-common 0x1E801000.
 *
 * Offsets de registres dérivés de drivers/iommu/mtk_iommu.c (GPL-2.0
 * cité) [THÉORIQUE] : sonde lecture seule. Aucune table de pages n'est
 * programmée — configureLarbPort() refuse explicitement (phase 2). */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_regs.h"

namespace cm1406 {

class CM1406IOMMU : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t mmReg0() const { return mm_reg0_; }
    uint32_t smiReg0() const { return smi_reg0_; }
    bool configureLarbPort(uint32_t larb, uint32_t port);  /* phase 2 : refus explicite */
private:
    IOMemoryDescriptor *mm_md_ = nullptr;
    IOMemoryDescriptor *smi_md_ = nullptr;
    volatile uint32_t *mm_ = nullptr;
    volatile uint32_t *smi_ = nullptr;
    uint32_t mm_reg0_ = 0;
    uint32_t smi_reg0_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
