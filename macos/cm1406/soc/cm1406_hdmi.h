/* SPDX-License-Identifier: MIT */
/* CM1406HDMI — pont ITE IT61620 (DSI 4 voies -> HDMI) sur I2C6.
 * Pilote Linux de référence : drivers/gpu/drm/bridge/ite-it61620.c (cité).
 * Registres du bridge : dump de config minimal [THÉORIQUE] en phase 1 ;
 * hotplug HDMI/DP : non implémenté (voir KNOWN_ISSUES). */
#pragma once
#include <DriverKit/IOService.h>
#include "cm1406_i2chid.h"

namespace cm1406 {

class CM1406HDMI : public IOService {
public:
    bool start(IOService *provider) override;
    bool bringUpBridge();
    bool readChipId(uint16_t *id);
private:
    CM1406I2CBus *bus_ = nullptr;
    bool probe();
};

}  // namespace cm1406
