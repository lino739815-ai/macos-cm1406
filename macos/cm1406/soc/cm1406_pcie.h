/* SPDX-License-Identifier: MIT */
/* CM1406PCIe — hôte PCIe MT8189 (mediatek,mt8189-pcie / mt8192-pcie) et
 * découverte du MT7925. Registres MAC : dérivés du pilote gen3
 * drivers/pci/controller/pcie-mediatek-gen3.c (GPL-2.0, cité) [THÉORIQUE].
 * Fenêtre MMIO [DÉMONTRÉE DTS] : 0x30000000 + 0x4000000. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>

namespace cm1406 {

class CM1406PCIe : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;

    bool linkUp() const { return link_up_; }
    uint16_t findDevice(uint16_t vendor, uint16_t device);
    /* Lecture config espace d'une fonction (bus 0) dans la fenêtre MMIO. */
    uint32_t readConfig32(uint32_t devfn, uint32_t offset);

private:
    volatile uint32_t *mac_ = nullptr;
    volatile uint8_t *mmio_ = nullptr;
    IOMemoryDescriptor *mac_md_ = nullptr;
    bool link_up_ = false;
    uint32_t rd(uint32_t off) const { return mac_[off / 4]; }
    void wr(uint32_t off, uint32_t v) { mac_[off / 4] = v; }
    bool trainLink();
};

}  // namespace cm1406
