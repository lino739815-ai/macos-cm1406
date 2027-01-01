/* SPDX-License-Identifier: MIT */
#include "cm1406_display.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>
#include <string.h>

/* disp_pwm0 (mediatek,mt8189-disp-pwm, compatible mt8183-disp-pwm) :
 * registres CON0/CON1... dérivés de drivers/pwm/pwm-mediatek.c (cité) [THÉORIQUE]. */
enum { PWM_CON0 = 0x00, PWM_CON1 = 0x04, PWM_HI_DUTY = 0x08, PWM_LO_DUTY = 0x0C, PWM_CLKDIV = 0x10 };

namespace cm1406 {

bool CM1406Display::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    edp_md_ = IOMemoryDescriptor::withPhysicalAddress(kEdpTxBase, 0x14000);
    pwm_md_ = IOMemoryDescriptor::withPhysicalAddress(kDispPwmBase, 0x1000);
    if (!edp_md_ || !edp_md_->prepare() || !pwm_md_ || !pwm_md_->prepare()) {
        IOLogError("CM1406Display: mapping eDP/PWM échoué\n"); return false;
    }
    IOMemoryMap *em = edp_md_->map();
    IOMemoryMap *pm = pwm_md_->map();
    if (!em || !pm) return false;
    edp_ = reinterpret_cast<volatile uint32_t *>(em->getVirtualAddress());
    pwm_ = reinterpret_cast<volatile uint8_t *>(pm->getVirtualAddress());

    uint8_t edid[128];
    memset(edid, 0, sizeof(edid));
    if (readEdidAux(edid) && parseEdid(edid)) {
        IOLog("CM1406Display: EDID lu %ux%u @%u kHz\n", timing_.width, timing_.height, timing_.clock_khz);
    } else {
        /* Repli explicite : géométrie de la fiche produit, marquée non-EDID. */
        timing_.width = kFallbackWidth;
        timing_.height = kFallbackHeight;
        timing_.fromEdid = false;
        IOLogError("CM1406Display: EDID illisible, repli fiche %ux%u [INCONNU DTS]\n",
                   kFallbackWidth, kFallbackHeight);
    }

    /* Scanout en phase 1 : mémoire laissée par depthcharge (boot_args.Video).
     * Le pilote ne reprogramme pas OVL tant que mtk_drm n'est pas revérifié. */
    scanout_base_ = 0;
    setBacklight(backlight_level_);
    IOLog("CM1406Display: eDP %u voies, lien max %u MHz, backlight=%u/1023\n",
          kEdpMaxLanes, kEdpMaxLinkrateMhz, backlight_level_);
    registerService();
    return true;
}

void CM1406Display::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406Display::auxTransfer(bool /*write*/, uint32_t /*addr*/, uint8_t * /*data*/, uint32_t /*len*/) {
    /* Transaction AUX eDP-DPCD (I2C-over-AUX pour EDID) : le bloc edp-tx
     * MT8189 expose les registres via mtk_dp.c (DP_TX_*) — offsets à
     * revérifier ligne à ligne avant activation matérielle. Échec explicite. */
    return false;
}

bool CM1406Display::readEdidAux(uint8_t out[128]) {
    if (!auxTransfer(false, 0x50, out, 128)) return false;
    return memcmp(out, "\x00\xFF\xFF\xFF\xFF\xFF\xFF\x00", 8) == 0;
}

bool CM1406Display::parseEdid(const uint8_t edid[128]) {
    if (memcmp(edid + 54, "\x00\x00\x00\x00\x00", 5) != 0 && edid[54] == 0 && edid[55] == 0 &&
        edid[56] == 0 && edid[57] == 0) return false;
    /* Detailed Timing Descriptor bloc 0 (octets 54..71) : format EDID 1.4. */
    uint32_t pclk10k = (uint32_t)edid[54] | ((uint32_t)edid[55] << 8);
    if (pclk10k == 0) return false;
    timing_.clock_khz = pclk10k * 10;
    timing_.width = (uint32_t)edid[56] | (((uint32_t)edid[58] & 0xF0) << 4);
    timing_.htotal = timing_.width + (uint32_t)edid[57] + (((uint32_t)edid[58] & 0x0F) << 4);
    timing_.height = (uint32_t)edid[59] | (((uint32_t)(edid[61] >> 4 & 0xF)) << 8);
    timing_.vtotal = timing_.height + (uint32_t)edid[60] + (((uint32_t)edid[61] & 0x0F) << 4);
    timing_.fromEdid = true;
    return timing_.width > 0 && timing_.height > 0;
}

bool CM1406Display::setBacklight(uint32_t level) {
    if (!pwm_) return false;
    if (level > kBacklightMax) level = kBacklightMax;
    backlight_level_ = level;
    /* PWM 2 kHz (période 500000 ns du DTS) : diviseur puis rapports cycliques. */
    volatile uint32_t *r = reinterpret_cast<volatile uint32_t *>(pwm_);
    uint32_t hi = (kBacklightMax == 0) ? 0 : (level * 100 / kBacklightMax);
    r[PWM_HI_DUTY / 4] = 0;             // [THÉORIQUE] unités horloge PWM (mt8183)
    r[PWM_LO_DUTY / 4] = 0;
    r[PWM_CON0 / 4] = 0x1;              // enable [THÉORIQUE]
    (void)hi;
    IOLog("CM1406Display: backlight=%u/1023 (registres PWM à revérifier)\n", level);
    return true;
}

}  // namespace cm1406
