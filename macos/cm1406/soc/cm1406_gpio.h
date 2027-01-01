/* SPDX-License-Identifier: MIT */
/* CM1406GPIO — pinctrl/GPIO MT8189 (pio@10005000) : SONDE.
 *
 * Le bloc pinctrl (mediatek,mt8189-pinctrl) expose la fenêtre principale
 * 0x10005000 (+ 9 fenêtres de banques dans le DTS) qui pilote notamment :
 * GPIO25 (alimentation panneau pp3300_edp_x), GPIO13 (backlight enable),
 * GPIO127 (reset IT61620), GPIO28 (HPD eDP), GPIO128 (IRQ HDMI).
 * Constantes GPIO : cm1406_regs.h [DÉMONTRÉ gpio-line-names].
 *
 * Les offsets des registres par banque (DIR/DIN/DOUT/IES...) dérivent de
 * pinctrl-mt8183.c / mtk_common (GPL-2.0 cités) [THÉORIQUE] : cette sonde
 * RELIT le premier mot de la fenêtre principale et journalise. AUCUNE
 * écriture GPIO n'est câblée : writeGpio()/setDirection() refusent
 * explicitement. C'est l'étape qui débloquera CM1406Panel::powerOn(),
 * le reset HDMI et le backlight-enable une fois les offsets revérifiés
 * ligne à ligne — jamais avant. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_regs.h"

namespace cm1406 {

class CM1406GPIO : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    uint32_t reg0() const { return reg0_; }
    bool writeGpio(uint32_t gpio, bool level);        /* phase 2 : refus explicite */
    bool setDirection(uint32_t gpio, bool output);    /* phase 2 : refus explicite */
    static constexpr uint64_t kBase = kPinctrlBase;
private:
    IOMemoryDescriptor *md_ = nullptr;
    volatile uint32_t *regs_ = nullptr;
    uint32_t reg0_ = 0;
    bool probed_ = false;
};

}  // namespace cm1406
