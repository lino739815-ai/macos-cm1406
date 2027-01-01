/* SPDX-License-Identifier: MIT */
#include "cm1406_wifi.h"
#include "cm1406_pcie.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>
#include <string.h>

namespace cm1406 {

bool CM1406WiFi::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    CM1406PCIe *pcie = static_cast<CM1406PCIe *>(provider);
    if (!pcie) { IOLogError("CM1406WiFi: provider PCIe absent\n"); return false; }
    devfn_ = pcie->findDevice(0x14C3, 0x7925);
    if (devfn_ == 0xFFFF) {
        IOLogError("CM1406WiFi: MT7925 introuvable (lien PCIe ? WIFI_KILL GPIO146 ?)\n");
        return false;
    }
    /* BAR de la fonction : l'utilisateur (wifid) la mappera ; le noyau ne
     * fait que publier l'anneau et les propriétés de découverte. */
    uint32_t bar_lo = pcie->readConfig32(devfn_, 0x10);
    uint32_t bar_hi = pcie->readConfig32(devfn_, 0x14);
    pcie_bar_base_ = ((uint64_t)bar_hi << 32) | (bar_lo & ~0xFull);
    bool is64 = (bar_lo & 0x6) == 0x4;
    IOLog("CM1406WiFi: MT7925 devfn=%u BAR0=0x%llx (64 bits: %d)\n", devfn_,
          (unsigned long long)pcie_bar_base_, (int)is64);

    shm_md_ = IOBufferMemoryDescriptor::inTaskWithOptions(nullptr, 0, sizeof(WifiShm));
    if (!shm_md_ || !shm_md_->prepare()) { IOLogError("CM1406WiFi: allocation shm échouée\n"); return false; }
    IOBufferMemoryDescriptor *buf = static_cast<IOBufferMemoryDescriptor *>(shm_md_);
    void *bytes = buf->getBytesNoCopy();
    if (!bytes) return false;
    memset(bytes, 0, sizeof(WifiShm));
    shm_ = static_cast<WifiShm *>(bytes);
    IOLog("CM1406WiFi: anneaux SPSC publiés (%s), en attente de cm1406-wifid\n", kWifiShmName);
    registerService();
    return true;
}

void CM1406WiFi::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406WiFi::doorbell() {
    if (!shm_) return false;
    /* Phase AuxKC : notification via socket Unix locale (patron N1X).
     * Ici on journalise : l'événement réveille la boucle de wifid. */
    IOLog("CM1406WiFi: doorbell (cmds=%u, events=%u)\n", shm_->cmds.size(), shm_->events.size());
    return true;
}

}  // namespace cm1406
