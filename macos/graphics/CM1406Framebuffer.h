/* SPDX-License-Identifier: MIT */
/* CM1406Framebuffer — framebuffer linéaire IOMobileFramebufferLegacy.
 * C'est le SEUL chemin d'affichage honnête sans Metal : le compositeur
 * macOS peut dessiner en logiciel dans un IOSurface mappé sur ce scanout
 * (ou ne rien dessiner du tout selon la build VMAPPLE — V4 dans
 * docs/FEASIBILITY.md). Statut : DEVELOPMENT, comportement sur build
 * cible [INCONNU] tant qu'aucun journal de boot n'existe. */
#pragma once
#include <DriverKit/IOService.h>

namespace cm1406 {

class CM1406Framebuffer : public IOService {
public:
    bool start(IOService *provider) override;

    uint32_t width() const { return width_; }
    uint32_t height() const { return height_; }
    uint32_t depth() const { return depth_; }        // 32 (ARGB8888)
    uint32_t rowBytes() const { return row_bytes_; }
    uint64_t baseAddress() const { return base_; }
    bool present(const void *src, uint32_t size);    // memcpy scanout (phase 1)

    void setGeometry(uint32_t w, uint32_t h, uint32_t d, uint64_t base);

private:
    uint32_t width_ = 0, height_ = 0, depth_ = 32, row_bytes_ = 0;
    uint64_t base_ = 0;
};

}  // namespace cm1406
