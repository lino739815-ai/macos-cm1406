/* SPDX-License-Identifier: MIT */
/* CM1406WiFi — côté noyau du MT7925, patron N1X (AirPortDriver + shm) :
 * - le noyau expose l'anneau SPSC (cm1406_abi.h) et l'interface en0 ;
 * - l'espace utilisateur (cm1406-wifid) programme la puce PCIe/BAR,
 *   charge les firmwares (firmware/redistributable/mediatek/mt7925/)
 *   et implémente scan/join.
 * Le protocole MCU MT7925 est dérivé de mt76 (GPL-2.0, cité) [THÉORIQUE]
 * tant qu'aucune trace matérielle n'existe. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include <DriverKit/IOBufferMemoryDescriptor.h>
#include "cm1406_abi.h"

namespace cm1406 {

class CM1406WiFi : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;

    WifiShm *shm() { return shm_; }
    bool doorbell();  // réveille wifid (sysctl/socket, phase AuxKC)

private:
    IOMemoryDescriptor *shm_md_ = nullptr;
    WifiShm *shm_ = nullptr;
    uint64_t pcie_bar_base_ = 0;
    uint16_t devfn_ = 0xFFFF;
    bool linked_ = false;
};

}  // namespace cm1406
