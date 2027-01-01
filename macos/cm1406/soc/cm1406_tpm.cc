/* SPDX-License-Identifier: MIT */
#include "cm1406_tpm.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

namespace cm1406 {

bool CM1406TPM::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    bus_ = static_cast<CM1406I2CBus *>(provider);
    if (!bus_) return false;
    if (!probe()) {
        IOLogError("CM1406TPM: Ti50 @0x%02x muet sur I2C3 (ap_i2c_tpm)\n", kTpmAddr);
        return false;
    }
    IOLog("CM1406TPM: SONDE Ti50 présent @0x%02x (I2C3) — présence seule, aucune commande TPM\n", kTpmAddr);
    probed_ = true;
    registerService();
    return true;
}

bool CM1406TPM::probe() {
    /* Présence seule : lecture 1 octet = acquittement d'adresse.
     * Le protocole Ti50 (registre de contrôle, FIFO, localités) n'est
     * ni implémenté ni nécessaire à macOS — voir l'en-tête. */
    uint8_t byte = 0;
    return bus_->readReg(kTpmAddr, 0x00, &byte, 1);
}

bool CM1406TPM::executeCommand() {
    IOLogError("CM1406TPM: executeCommand() hors périmètre (aucun usage macOS du Ti50)\n");
    return false;
}

}  // namespace cm1406
