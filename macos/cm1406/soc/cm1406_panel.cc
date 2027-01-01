/* SPDX-License-Identifier: MIT */
#include "cm1406_panel.h"
#include <DriverKit/IOExtensiblePaniclog.h>

namespace cm1406 {

bool CM1406Panel::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    IOLog("CM1406Panel: SONDE edp-panel — pp3300_edp_x via GPIO%u (délai %u ms), "
          "backlight-en GPIO%u, HPD GPIO%u\n",
          kPowerGpio, kPowerDelayMs, kBacklightEnableGpio, kHpdGpio);
    IOLog("CM1406Panel: séquence NON exécutée (écritures GPIO non câblées : CM1406GPIO est en sonde)\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406Panel::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406Panel::powerOn() {
    /* Séquence cible une fois le pilote GPIO câblé :
     *   GPIO25=1 (pp3300_edp_x) -> attendre 500 ms -> HPD GPIO28 -> lien
     *   eDP (CM1406Display) -> GPIO13=1 (backlight enable).
     * Aujourd'hui : aucun moyen d'écrire les GPIO, donc échec explicite. */
    IOLogError("CM1406Panel: powerOn() non exécuté — écritures GPIO non câblées (CM1406GPIO sonde, phase 2)\n");
    return false;
}

bool CM1406Panel::powerOff() {
    IOLogError("CM1406Panel: powerOff() non exécuté — écritures GPIO non câblées (CM1406GPIO sonde, phase 2)\n");
    return false;
}

}  // namespace cm1406
