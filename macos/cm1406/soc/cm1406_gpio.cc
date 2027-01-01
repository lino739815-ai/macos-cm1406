/* SPDX-License-Identifier: MIT */
#include "cm1406_gpio.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* Premier mot de la fenêtre principale pinctrl [THÉORIQUE : noms exacts
 * (DIR/DIN/DOUT par banque) à revérifier dans pinctrl-mt8183.c]. */
enum { PINCTRL_REG0 = 0x00 };

namespace cm1406 {

bool CM1406GPIO::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    md_ = IOMemoryDescriptor::withPhysicalAddress(kPinctrlBase, kPinctrlSize);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406GPIO: mapping pinctrl échoué\n"); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;

    reg0_ = regs_[PINCTRL_REG0 / 4];
    IOLog("CM1406GPIO: SONDE pinctrl@0x%llx reg0=0x%08x (fenêtre principale, +9 banques DTS)\n",
          (unsigned long long)kPinctrlBase, reg0_);
    IOLog("CM1406GPIO: écritures GPIO non câblées (phase 2) — panneau/HDMI/backlight restent en sonde\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406GPIO::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406GPIO::writeGpio(uint32_t /*gpio*/, bool /*level*/) {
    IOLogError("CM1406GPIO: writeGpio() non implémenté (offsets par banque à revérifier)\n");
    return false;
}

bool CM1406GPIO::setDirection(uint32_t /*gpio*/, bool /*output*/) {
    IOLogError("CM1406GPIO: setDirection() non implémenté (offsets par banque à revérifier)\n");
    return false;
}

}  // namespace cm1406
