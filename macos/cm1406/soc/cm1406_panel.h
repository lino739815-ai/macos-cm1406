/* SPDX-License-Identifier: MIT */
/* CM1406Panel — panneau eDP interne (edp-panel) : séquence SONDE.
 *
 * Séquence DTS (skywalker.dtsi + tarkin.dts) [DÉMONTRÉ] :
 *   1. régulateur fixe pp3300_edp_x (3,3 V, off-on-delay 500 ms) activé
 *      par EN_PP3300_EDP_X (GPIO25) — sur Tarkin, le DTS supprime
 *      « regulator-boot-on » : l'alimentation est donc pilotée, pas figée ;
 *   2. panneau alimenté, détection HPD sur GPIO28 ;
 *   3. rétroéclairage : enable-gpios GPIO13 (EDP_BL_EN_1V8) + PWM
 *      disp_pwm0 (dans CM1406Display).
 * Les timings du panneau ne sont PAS dans le DTS (edp-panel générique) :
 * ils se lisent par EDID sur le canal AUX eDP (CM1406Display).
 *
 * CM1406GPIO existe désormais en sonde lecture seule, mais ses écritures
 * refusent encore (offsets par banque [THÉORIQUE]) : powerOn()/powerOff()
 * journalisent donc la séquence et refusent — jamais d'exécution simulée.
 * Le câblage viendra quand les écritures GPIO seront revérifiées. */
#pragma once
#include <DriverKit/IOService.h>
#include "cm1406_regs.h"

namespace cm1406 {

class CM1406Panel : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
    bool powerOn();   /* séquence complète — refuse tant qu'il n'y a pas de GPIO */
    bool powerOff();
    static constexpr uint32_t kPowerGpio = kGpioEdpPwr;        /* 25 */
    static constexpr uint32_t kBacklightEnableGpio = kGpioEdpBlEn; /* 13 */
    static constexpr uint32_t kHpdGpio = kGpioEdpHpd;          /* 28 */
    static constexpr uint32_t kPowerDelayMs = 500;             /* off-on-delay-us du DTS */
private:
    bool probed_ = false;
};

}  // namespace cm1406
