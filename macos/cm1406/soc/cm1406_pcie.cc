/* SPDX-License-Identifier: MIT */
#include "cm1406_pcie.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* Registres PCIe MAC MT8189 (gen3, pcie-mediatek-gen3.c — cité). */
enum {
    PCIE_MAC_VERSION = 0x000, PCIE_MAC_INT_ENABLE = 0x004,
    PCIE_MAC_LINK_STATUS = 0x144, PCIE_MAC_LTSSM_STATUS = 0x150,
    PCIE_MAC_RC_BAR0 = 0x410, PCIE_MAC_RC_BAR1 = 0x414,
    PCIE_MAC_RC_BAR2 = 0x418, PCIE_MAC_RC_BAR3 = 0x41C,
};

namespace cm1406 {

bool CM1406PCIe::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    mac_md_ = IOMemoryDescriptor::withPhysicalAddress(kPcieBase, 0x4000);
    if (!mac_md_ || !mac_md_->prepare()) { IOLogError("CM1406PCIe: mapping MAC échoué\n"); return false; }
    IOMemoryMap *mm = mac_md_->map();
    if (!mm) return false;
    mac_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());

    IOLog("CM1406PCIe: MAC @0x%llx version=0x%x SPI=%u\n",
          (unsigned long long)kPcieBase, rd(PCIE_MAC_VERSION), kPcieSpi);

    link_up_ = trainLink();
    IOLog("CM1406PCIe: lien %s\n", link_up_ ? "établi" : "absent (pas de MT7925 ou PERST non libéré)");
    if (link_up_) {
        uint16_t fn = findDevice(0x14C3, 0x7925);  // MediaTek MT7925
        IOLog("CM1406PCIe: MT7925 %s\n", fn != 0xFFFF ? "trouvé" : "introuvable");
    }
    registerService();
    return true;
}

void CM1406PCIe::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406PCIe::trainLink() {
    /* PERST (GPIO49) et CLKREQ (GPIO50) sont gérés par les pinctrls de la
     * plateforme (CM1406Platform) avant cet appel ; ici on attend LTSSM=L0. */
    for (int i = 0; i < 10000; i++) {
        uint32_t ltssm = (rd(PCIE_MAC_LTSSM_STATUS) >> 0) & 0xFF;
        uint32_t link = (rd(PCIE_MAC_LINK_STATUS) >> 16) & 0x3F;  // vitesse négociée (1=2.5GT/s..)
        if (ltssm == 0x10 || ltssm == 0x11) {  // L0 / L0s (gen3 driver)
            IOLog("CM1406PCIe: LTSSM actif, vitesse=%u\n", link);
            return true;
        }
    }
    return false;
}

uint32_t CM1406PCIe::readConfig32(uint32_t devfn, uint32_t offset) {
    /* Fenêtre MMIO DTM : base + (devfn<<12) + offset (accès mémoire PCI type ECAM custom MTK).
     * [THÉORIQUE] format d'adresse à revérifier contre pcie-mediatek-gen3. */
    if (!mmio_) return 0xFFFFFFFFu;
    volatile uint32_t *p = reinterpret_cast<volatile uint32_t *>(mmio_ + ((devfn & 0xFF) << 12) + (offset & 0xFFF));
    return *p;
}

uint16_t CM1406PCIe::findDevice(uint16_t vendor, uint16_t device) {
    for (uint32_t devfn = 0; devfn < 32 * 8; devfn++) {
        uint32_t id = readConfig32(devfn, 0x00);
        if (id == 0xFFFFFFFFu) continue;
        if ((id & 0xFFFF) == vendor && ((id >> 16) & 0xFFFF) == device) return (uint16_t)devfn;
    }
    return 0xFFFF;
}

}  // namespace cm1406
