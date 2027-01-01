/* SPDX-License-Identifier: MIT */
/* CM1406DSI — contrôleur DSI0 MT8189 (dsi@14016000, SPI 326) : SONDE.
 *
 * Le DSI0 alimente le chemin HDMI externe : 4 voies DSI vers le bridge
 * ITE IT61620 (dsi-lanes=4, skywalker.dtsi), PHY associée mipi_tx_config0.
 * Offsets de registres dérivés de drivers/gpu/drm/mediatek/mtk_dsi.c
 * (GPL-2.0 cité) [THÉORIQUE] : la sonde les RELIT et journalise, elle ne
 * programme aucun mode vidéo. La programmation (timings, séquence
 * d'initialisation DSI) est la phase 2 — programVideoMode() la refuse
 * explicitement tant qu'elle n'est pas revérifiée ligne à ligne. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>

namespace cm1406 {

class CM1406DSI : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t conCtrl() const { return con_ctrl_; }
    uint32_t modeCtrl() const { return mode_ctrl_; }
    bool programVideoMode();  /* phase 2 : échec explicite, voir .cc */
    static constexpr uint32_t kLanes = 4;  /* dsi-lanes IT61620 (skywalker.dtsi) */
private:
    IOMemoryDescriptor *md_ = nullptr;
    volatile uint32_t *regs_ = nullptr;
    uint32_t con_ctrl_ = 0;
    uint32_t mode_ctrl_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
