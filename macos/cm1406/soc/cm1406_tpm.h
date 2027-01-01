/* SPDX-License-Identifier: MIT */
/* CM1406TPM — puce de sécurité Ti50 (tpm@50 sur I2C3) : SONDE PRÉSENCE.
 *
 * Le Ti50 (google,ti50/google,cr50, IRQ GPIO138) gère le boot vérifié
 * ChromeOS : macOS n'en a aucun usage fonctionnel (pas de Secure
 * Enclave à apparier, pas de PCR à lire pour démarrer). Ce pilote se
 * limite donc à une sonde de présence I2C (même patron que CM1406HDMI) :
 * acquittement sur l'adresse 0x50. Aucune commande TPM (localités, FIFO,
 * PCR) n'est construite ni émise — executeCommand() refuse explicitement.
 * Toucher au protocole du Ti50 est hors périmètre et sans objet ici. */
#pragma once
#include <DriverKit/IOService.h>
#include "cm1406_i2chid.h"

namespace cm1406 {

class CM1406TPM : public IOService {
public:
    bool start(IOService *provider) override;
    bool probed() const { return probed_; }
    bool executeCommand();  /* hors périmètre macOS : refus explicite */
private:
    CM1406I2CBus *bus_ = nullptr;
    bool probe();
    bool probed_ = false;
};

}  // namespace cm1406
