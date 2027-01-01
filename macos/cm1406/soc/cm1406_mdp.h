/* SPDX-License-Identifier: MIT */
/* CM1406MDP — pipeline de composition MT8189 (MMSYS) : SONDE.
 *
 * MT8189 n'a pas de nœud « mdp@ » : la composition DRM (mtk_drm_ddp_comp)
 * passe par disp_ovl0_4l/disp_ovl1_4l (OVL matériel) -> rdma -> color/
 * ccorr/aal/gamma/dither -> mutex -> sortie (eDP, DSI0 ou DP-TX), sous
 * MMSYS 0x14000000 avec déclenchement mutex/GCE. Adresses et IRQ :
 * cm1406_regs.h (mt8189.dtsi) [DÉMONTRÉ].
 *
 * Cette sonde mappe et RELIT ovl0/rdma0/mutex (offsets [THÉORIQUE] :
 * mtk_disp_ovl.c / mtk_disp_rdma.c, GPL-2.0 cités) et journalise. Elle ne
 * programme AUCUN scanout : configurer une surface exige la géométrie
 * EDID de CM1406Display + la séquence mutex complète — phase 2.
 * configureScanout() refuse donc explicitement pour l'instant. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_regs.h"

namespace cm1406 {

class CM1406MDP : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t ovlCon() const { return ovl_con_; }
    uint32_t rdmaIntEnable() const { return rdma_int_enable_; }
    bool configureScanout(uint64_t base, uint32_t width, uint32_t height);  /* phase 2 */
    static constexpr uint64_t kOvl0Base = kDispOvl0Base;
    static constexpr uint64_t kOvl1Base = kDispOvl1Base;    /* 2e chemin (HDMI) */
    static constexpr uint64_t kRdma0Base = kDispRdma0Base;
    static constexpr uint64_t kRdma1Base = kDispRdma1Base;
private:
    IOMemoryDescriptor *ovl_md_ = nullptr;
    IOMemoryDescriptor *rdma_md_ = nullptr;
    IOMemoryDescriptor *mutex_md_ = nullptr;
    volatile uint32_t *ovl_ = nullptr;
    volatile uint32_t *rdma_ = nullptr;
    volatile uint32_t *mutex_ = nullptr;
    uint32_t ovl_con_ = 0;
    uint32_t rdma_int_enable_ = 0;
    uint32_t mutex_reg0_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
