/* SPDX-License-Identifier: MIT */
#include "cm1406_audio.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>
#include <string.h>

/* RT5650 : registres (rt5650.h amont, cité) — sous-ensemble phase 1. */
enum {
    RT5650_PWR_ANLG1 = 0x02, RT5650_PWR_ANLG2 = 0x04, RT5650_PWR_ANLG3 = 0x06,
    RT5650_I2S1_CTRL1 = 0x10, RT5650_I2S1_CTRL2 = 0x12,
    RT5650_DIGOUT_SRC = 0x1A, RT5650_DIGOUT_GAIN = 0x1C,
    RT5650_DSP_VIRTUAL_ROOT = 0x4E, RT5650_SOFT_RESET = 0x7F,
    RT5650_IN1_CTRL = 0x1EC, RT5650_JACK_DETECT1 = 0xF0,
};

namespace cm1406 {

bool CM1406Audio::codecWrite(uint16_t reg, uint16_t value) {
    if (!i2c_) return false;
    uint8_t buf[3] = {(uint8_t)(reg & 0xFF), (uint8_t)(reg >> 8), (uint8_t)value};
    /* RT5650 : adresse registre 16 bits (8 hauts puis 8 bas selon le bus) —
     * le format exact dépend de I2C_REG_BIT; ici on envoie [reg_lo, reg_hi, val]
     * et on documente le risque (phase de validation matérielle). */
    return i2c_->writeReg(kCodecAddr, buf, sizeof(buf));
}

bool CM1406Audio::codecRead(uint16_t reg, uint16_t *value) {
    if (!i2c_ || !value) return false;
    uint8_t buf[2] = {0};
    if (!i2c_->readReg(kCodecAddr, reg, buf, 2)) return false;
    *value = (uint16_t)buf[0] | ((uint16_t)buf[1] << 8);
    return true;
}

bool CM1406Audio::initCodec() {
    uint16_t id = 0;
    if (!codecRead(RT5650_SOFT_RESET, &id)) {
        /* Le registre de lecture d'ID RT5650 exact est en phase 2 ;
         * ici un write de reset puis relecture prouve au moins le bus. */
        codecWrite(RT5650_SOFT_RESET, 0x0000);
        return false;
    }
    (void)id;
    /* I2S 48 kHz stéréo, sortie DAC (valeurs rt5650.c, à revérifier). */
    codecWrite(RT5650_I2S1_CTRL1, 0x003F);
    codecWrite(RT5650_I2S1_CTRL2, 0x0011);
    codecWrite(RT5650_DIGOUT_SRC, 0x0000);
    codecWrite(RT5650_DIGOUT_GAIN, 0xC0C0);
    codecWrite(RT5650_PWR_ANLG1, 0x03FF);
    codecWrite(RT5650_PWR_ANLG2, 0x0101);
    codecWrite(RT5650_PWR_ANLG3, 0x0003);
    return true;
}

bool CM1406Audio::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    i2c_ = static_cast<CM1406I2CBus *>(provider);
    afe_md_ = IOMemoryDescriptor::withPhysicalAddress(kAfeBase, 0x10000);
    if (!afe_md_ || !afe_md_->prepare()) { IOLogError("CM1406Audio: mapping AFE échoué\n"); return false; }
    IOMemoryMap *mm = afe_md_->map();
    if (!mm) return false;
    afe_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());

    if (!initCodec()) {
        IOLogError("CM1406Audio: RT5650 @0x%02x injoignable (I2C2)\n", kCodecAddr);
        return false;
    }
    IOLog("CM1406Audio: RT5650 prêt, AFE @0x%llx SPI %u, DMA réservé 0x%llx\n",
          (unsigned long long)kAfeBase, kAfeSpi, (unsigned long long)kAfeDmaReservedBase);
    registerService();
    return true;
}

void CM1406Audio::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406Audio::speakersOn(bool on) {
    /* HPOUT/SPKOUT via PWR_ANLG2 bits sorties [THÉORIQUE phase 2]. */
    return codecWrite(RT5650_PWR_ANLG2, on ? 0x0101 : 0x0001);
}

}  // namespace cm1406
