/* SPDX-License-Identifier: MIT */
#include "cm1406_gpu.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

/* Registres Mali Valhall (GPU_MODEL/helpers Panfrost, GPL-2.0 cité) :
 * GPU_ID à +0x004 [THÉORIQUE pour ce SKU : à confirmer par lecture]. */
enum { GPU_ID = 0x004, GPU_LATEST_FLUSH = 0x008, GPU_MODEL = 0x00C };

namespace cm1406 {

bool CM1406GPU::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    md_ = IOMemoryDescriptor::withPhysicalAddress(kGpuBase, kGpuSize);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406GPU: mapping échoué\n"); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;

    uint32_t gpu_id = regs_[GPU_ID / 4];
    uint32_t model = regs_[GPU_MODEL / 4];
    IOLog("CM1406GPU: GPU_ID=0x%08x MODEL=0x%08x (compatible arm,mali-valhall-jm)\n", gpu_id, model);
    IOLog("CM1406GPU: aucun backend Metal pour Mali — accelerateur NON publié (BLOCKED)\n");
    probed_ = true;
    registerService();
    return true;
}

void CM1406GPU::stop(IOService *provider) { IOService::stop(provider); }

}  // namespace cm1406
