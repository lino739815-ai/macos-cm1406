/* SPDX-License-Identifier: MIT */
/* CM1406USB — pont xHCI MMIO MT8189 -> AppleUSBXHCIPCI.
 * Patron Pectin (docs/apple-usb.md) adapté : chaque contrôleur xHCI
 * MediaTek (MMIO + "ippc") est présenté au pilote USB Apple comme un
 * périphérique PCI synthétique (espace de configuration en RAM).
 * Carte DTS [DÉMONTRÉ] : voir cm1406_regs.h (SSUSB0..4).
 */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>

namespace cm1406 {

struct XhciDesc {
    uint64_t mac_base;
    uint64_t ippc_offset;   // mac_base + 0x3e00 sur MT8189 (reg-names "ippc")
    uint64_t mac_size;
    uint32_t spi;
    const char *name;       // "SSUSB0".."SSUSB4"
    bool present;           // xhci3 a une taille mac de 0x2e00, les autres 0x1000
};

/* En-tête PCI synthétique (256 octets) écrit pour AppleUSBXHCIPCI. */
struct PciConfigSpace {
    uint16_t vendor_id;     // 0x1B73 (Renesas) — xHCI générique reconnu par AppleUSBXHCIPCI
    uint16_t device_id;     // 0x1100 (uPD720202, xHCI 1.0)
    uint16_t command;
    uint16_t status;
    uint8_t revision;
    uint8_t prog_if;        // 0x30 = xHCI
    uint8_t subclass;       // 0x0C
    uint8_t class_code;     // 0x0C (serial bus) -> classe 0x0C03xx
    uint8_t reserved[8];
    uint8_t header_type;
    uint8_t reserved2[3];
    uint32_t bar0_lo;       // adresse MMIO du xHCI (mac)
    uint32_t bar0_hi;
    uint32_t bar1_lo;
    uint32_t bar1_hi;
    uint32_t cardbus_cis;
    uint16_t subsystem_vendor;
    uint16_t subsystem_id;
    uint32_t rom_bar;
    uint8_t cap_ptr;
    uint8_t reserved3[7];
    uint32_t reserved4[4];
    uint8_t interrupt_line;
    uint8_t interrupt_pin;
    uint8_t min_gnt;
    uint8_t max_lat;
};

class CM1406USB : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
    static const XhciDesc *controllers(uint32_t *count);

private:
    bool publishController(const XhciDesc &d, uint32_t index);
    static PciConfigSpace makeConfigSpace(const XhciDesc &d);
};

}  // namespace cm1406
