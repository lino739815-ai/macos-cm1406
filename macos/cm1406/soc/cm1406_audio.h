/* SPDX-License-Identifier: MIT */
/* CM1406Audio — AFE MT8189 (0x11050000) + codec Realtek RT5650 (I2C2 @0x1A).
 * Remplace le NAudio8825 des autres cartes Skywalker : le DTS TARKIN
 * est la seule source valable pour le CM1406 (lien I2SOUT0/I2SIN0, DMIC0).
 * Registres RT5650 : dérivés de sound/soc/codecs/rt5650.c (cité) [THÉORIQUE].
 * Sortie seule en phase 1 ; microphone (DMIC) en phase 2. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include "cm1406_i2chid.h"

namespace cm1406 {

class CM1406Audio : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool codecWrite(uint16_t reg, uint16_t value);
    bool codecRead(uint16_t reg, uint16_t *value);
    bool speakersOn(bool on);
private:
    IOMemoryDescriptor *afe_md_ = nullptr;
    volatile uint32_t *afe_ = nullptr;
    CM1406I2CBus *i2c_ = nullptr;
    bool initCodec();
};

}  // namespace cm1406
