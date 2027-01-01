/* SPDX-License-Identifier: MIT */
/* CM1406GPU — SONDE lecture seule du Mali-G57 (gpu@13000000).
 *
 * Aucun pilote Metal pour Mali n'existe publiquement [DÉMONTRÉ par absence —
 * voir docs/GRAPHICS.md]. Ce pilote :
 *   - lit les registres d'identification Valhall accessibles (GPU_ID…) ;
 *   - NE publie PAS d'IOAccelerator, NE prétend pas accélérer quoi que ce soit.
 * Toute tentative d'initialiser le GPU (job slots, power model) est hors
 * périmètre tant qu'un backend Metal n'existe pas. */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>

namespace cm1406 {

class CM1406GPU : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    bool probed() const { return probed_; }
private:
    IOMemoryDescriptor *md_ = nullptr;
    volatile uint32_t *regs_ = nullptr;
    bool probed_ = false;
};

}  // namespace cm1406
