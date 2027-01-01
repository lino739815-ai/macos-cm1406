/* SPDX-License-Identifier: MIT */
#include "cm1406_usb.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>
#include <string.h>

namespace cm1406 {

/* Table [DÉMONTRÉE par les DTS] — xhci0..4, reg-names "mac","ippc". */
static const XhciDesc kControllers[] = {
    {kXhci0Base, 0x11203e00ull, kXhciMacSize,  kXhci0Spi, "SSUSB0", true},
    {kXhci1Base, 0x11213e00ull, kXhciMacSize,  kXhci1Spi, "SSUSB1", true},
    {kXhci2Base, 0x11223e00ull, kXhciMacSize,  kXhci2Spi, "SSUSB2", true},  // caméra (pp3300_ucam_x)
    {kXhci3Base, 0x11263e00ull, kXhci3MacSize, kXhci3Spi, "SSUSB3", true},  // hub interne 411/5411
    {kXhci4Base, 0x11273e00ull, kXhciMacSize,  kXhci4Spi, "SSUSB4", true},  // Bluetooth MT7925
};

const XhciDesc *CM1406USB::controllers(uint32_t *count) {
    *count = (uint32_t)(sizeof(kControllers) / sizeof(kControllers[0]));
    return kControllers;
}

PciConfigSpace CM1406USB::makeConfigSpace(const XhciDesc &d) {
    PciConfigSpace cfg;
    memset(&cfg, 0, sizeof(cfg));
    cfg.vendor_id = 0x1B73;
    cfg.device_id = 0x1100;
    cfg.command = 0x0006;       // mémoire + bus master
    cfg.revision = 0x02;
    cfg.prog_if = 0x30;         // xHCI
    cfg.subclass = 0x03;
    cfg.class_code = 0x0C;
    cfg.bar0_lo = (uint32_t)d.mac_base;
    cfg.bar0_hi = (uint32_t)(d.mac_base >> 32);
    cfg.cap_ptr = 0x40;
    cfg.interrupt_pin = 1;
    cfg.interrupt_line = (uint8_t)(d.spi + 32);  // SPI GIC -> INTID (documenté, pas programmé ici)
    return cfg;
}

bool CM1406USB::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    uint32_t n = 0;
    const XhciDesc *list = controllers(&n);
    /* Prérequis plateforme : horloges SSUSB + domaines SCPSYS doivent être
     * alimentés par CM1406Platform avant tout accès MMIO (voir docs). */
    for (uint32_t i = 0; i < n; i++) {
        if (!list[i].present) continue;
        publishController(list[i], i);
    }
    registerService();
    return true;
}

void CM1406USB::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406USB::publishController(const XhciDesc &d, uint32_t /*index*/) {
    /* Sonde lecture seule : vérifier que le MAC répond (HCIVERSION à +0x10 du CAP). */
    IOMemoryDescriptor *md = IOMemoryDescriptor::withPhysicalAddress(d.mac_base, 0x1000);
    if (!md || !md->prepare()) {
        IOLogError("CM1406USB: %s mapping MMIO échoué\n", d.name);
        return false;
    }
    IOMemoryMap *mm = md->map();
    if (!mm) return false;
    volatile uint32_t *cap = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    uint8_t caplen = (uint8_t)(cap[0] & 0xFF);
    uint32_t hciversion = cap[(0x10 / 4)] >> 16;
    IOLog("CM1406USB: %s @0x%llx caplen=%u HCIVERSION=0x%x SPI=%u\n", d.name,
          (unsigned long long)d.mac_base, caplen, hciversion, d.spi);

    PciConfigSpace cfg = makeConfigSpace(d);
    (void)cfg;  // publié via IOService dans l'injection AuxKC (voir build.sh) : ici on journalise
    if (caplen == 0) {
        IOLogError("CM1406USB: %s CAPLENGTH=0 (horloge/domaine d'alimentation absent ?)\n", d.name);
        return false;
    }
    return true;
}

}  // namespace cm1406
