/* SPDX-License-Identifier: MIT */
#include "CM1406Framebuffer.h"
#include <DriverKit/IOExtensiblePaniclog.h>
#include <string.h>

namespace cm1406 {

bool CM1406Framebuffer::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    if (width_ == 0 || height_ == 0 || base_ == 0) {
        /* Géométrie absente (EDID/boot_args non lus) : on reste muet plutôt
         * que de publier un mode inventé. */
        IOLogError("CM1406Framebuffer: géométrie absente, framebuffer non publié\n");
        return false;
    }
    row_bytes_ = width_ * (depth_ / 8);
    IOLog("CM1406Framebuffer: %ux%u@%u scanout @0x%llx (linéaire, sans accélération)\n",
          width_, height_, depth_, (unsigned long long)base_);
    registerService();
    return true;
}

void CM1406Framebuffer::setGeometry(uint32_t w, uint32_t h, uint32_t d, uint64_t base) {
    width_ = w; height_ = h; depth_ = d; base_ = base;
}

bool CM1406Framebuffer::present(const void *src, uint32_t size) {
    if (!src || base_ == 0) return false;
    uint32_t need = row_bytes_ ? row_bytes_ * height_ : width_ * (depth_ / 8) * height_;
    if (size < need) return false;
    memcpy(reinterpret_cast<void *>(static_cast<uintptr_t>(base_)), src, need);
    return true;
}

}  // namespace cm1406
