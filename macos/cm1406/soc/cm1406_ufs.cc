/* SPDX-License-Identifier: MIT */
#include "cm1406_ufs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

enum { UFSHCI_VER = 0x00 };  /* registre VER du standard UFSHCI [THÉORIQUE SKU] */

namespace cm1406 {

bool CM1406UFS::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    md_ = IOMemoryDescriptor::withPhysicalAddress(kUfsBase, kUfsSize);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406UFS: mapping UFShci échoué\n"); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;

    ver_ = regs_[UFSHCI_VER / 4];
    IOLog("CM1406UFS: SONDE ufshci@0x%llx SPI%u VER=0x%08x — status=disabled dans mt8189.dtsi (Tarkin sur eMMC)\n",
          (unsigned long long)kUfsBase, kUfsSpi, ver_);
    probed_ = true;
    registerService();
    return true;
}

void CM1406UFS::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406UFS::initController() {
    IOLogError("CM1406UFS: initController() non implémenté (matériel désactivé par le DTS Tarkin)\n");
    return false;
}

}  // namespace cm1406
