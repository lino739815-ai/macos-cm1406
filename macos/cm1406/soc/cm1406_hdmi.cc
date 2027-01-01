/* SPDX-License-Identifier: MIT */
#include "cm1406_hdmi.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

namespace cm1406 {

bool CM1406HDMI::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    bus_ = static_cast<CM1406I2CBus *>(provider);
    if (!bus_) return false;
    if (!probe()) {
        IOLogError("CM1406HDMI: IT61620 @0x%02x muet sur I2C6\n", kHdmiBridgeAddr);
        return false;
    }
    registerService();
    return true;
}

bool CM1406HDMI::probe() {
    uint8_t id[2] = {0};
    /* IT61620 : les registres d'identification varient selon le mode ;
     * on sonde d'abord la présence (ACK) via une lecture 1 octet. */
    return bus_->readReg(kHdmiBridgeAddr, 0x00, id, 1);
}

bool CM1406HDMI::readChipId(uint16_t *id) {
    uint8_t buf[2] = {0};
    if (!bus_ || !id) return false;
    if (!bus_->readReg(kHdmiBridgeAddr, 0x00, buf, 2)) return false;
    *id = (uint16_t)buf[0] | ((uint16_t)buf[1] << 8);
    return true;
}

bool CM1406HDMI::bringUpBridge() {
    /* Séquence de démarrage du bridge (reset GPIO127, config DSI->HDMI) :
     * volontairement non câblée en phase 1 — les registres ITE ne sont pas
     * dans le DTS et doivent être dérivés d'ite-it61620.c avant écriture. */
    IOLogError("CM1406HDMI: bring-up bridge non implémenté (phase 1 sonde)\n");
    return false;
}

}  // namespace cm1406
