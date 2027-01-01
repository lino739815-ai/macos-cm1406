/* SPDX-License-Identifier: MIT */
#include "cm1406_sd.h"
#include <DriverKit/IOExtensiblePaniclog.h>

enum { SD_REG0 = 0x00 };  /* [THÉORIQUE] premier mot MSDC, famille mmc-mtk */

namespace cm1406 {

bool CM1406SD::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    md_ = IOMemoryDescriptor::withPhysicalAddress(kSdBase, kSdSize);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406SD: mapping MSDC1 échoué\n"); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;

    reg0_ = regs_[SD_REG0 / 4];
    IOLog("CM1406SD: SONDE mmc1@0x%llx SPI%u reg0=0x%08x — status=disabled dans mt8189.dtsi (Tarkin)\n",
          (unsigned long long)kSdBase, kSdSpi, reg0_);
    probed_ = true;
    registerService();
    return true;
}

void CM1406SD::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406SD::initCard() {
    IOLogError("CM1406SD: initCard() non implémenté (matériel désactivé par le DTS Tarkin)\n");
    return false;
}

}  // namespace cm1406
