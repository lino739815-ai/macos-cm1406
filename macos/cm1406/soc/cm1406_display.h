/* SPDX-License-Identifier: MIT */
/* CM1406Display — affichage interne eDP + rétroéclairage PWM.
 *
 * Stratégie honnête (voir docs/GRAPHICS.md) : sans Metal sur Mali, le seul
 * chemin d'image réaliste est un framebuffer linéaire publié via
 * IOMobileFramebufferLegacy (macos/graphics). Ce pilote :
 *   - programme/relit le lien eDP (EDID via AUX) [registres edp-tx :
 *     dérivés de drivers/gpu/drm/mediatek/mtk_dp.c, GPL-2.0 cité, THÉORIQUE] ;
 *   - pilote le rétroéclairage (disp_pwm0, 0..1023) ;
 *   - expose la géométrie (timings lus par EDID, jamais inventés :
 *     1920x1200 = fiche produit, défaut de secours seulement).
 * La programmation OVL/RDMA (mtk_drm) est en phase 2 : tant qu'elle n'est
 * pas câblée, le pilote se contente du scanout laissé par depthcharge.
 */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_regs.h"

namespace cm1406 {

struct DisplayTiming {
    uint32_t width = 0, height = 0;
    uint32_t htotal = 0, vtotal = 0;
    uint32_t clock_khz = 0;   // pixel clock
    bool fromEdid = false;
};

class CM1406Display : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;

    DisplayTiming timing() const { return timing_; }
    bool readEdidAux(uint8_t out[128]);           // EDID via canal AUX eDP-DPCD
    bool setBacklight(uint32_t level_0_1023);     // pwm-backlight DTS
    uint32_t backlight() const { return backlight_level_; }
    uint64_t scanoutBase() const { return scanout_base_; }

    static constexpr uint32_t kFallbackWidth = 1920;   // fiche CM1406 [INCONNU du DTS]
    static constexpr uint32_t kFallbackHeight = 1200;  // idem

private:
    IOMemoryDescriptor *edp_md_ = nullptr;
    IOMemoryDescriptor *pwm_md_ = nullptr;
    volatile uint32_t *edp_ = nullptr;
    volatile uint8_t *pwm_ = nullptr;
    DisplayTiming timing_{};
    uint32_t backlight_level_ = kBacklightDefault;
    uint64_t scanout_base_ = 0;

    bool auxTransfer(bool write, uint32_t addr, uint8_t *data, uint32_t len);
    bool parseEdid(const uint8_t edid[128]);
};

}  // namespace cm1406
