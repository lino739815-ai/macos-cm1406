/* SPDX-License-Identifier: MIT */
/* CM1406Touchpad / CM1406Touchscreen — HID-over-I2C sur MT8189.
 * Buses [DÉMONTRÉES DTS] : touchpad I2C7 (0x11F30000, IRQ GPIO125),
 * tactile I2C4 (0x11D71000, IRQ GPIO15). Registres I2C MT8188 : dérivés de
 * drivers/i2c/busses/i2c-mt65xx.c (GPL-2.0, cité) [THÉORIQUE].
 * Le pilote sonde les adresses des variantes Tarkin et déclare celle qui
 * répond : touchpad hid-over-i2c@0x15 / elan@0x2C ; tactile elan@0x10 /
 * parade@0x24 (pack façade : voir docs/HARDWARE.md).
 */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include <HIDDriverKit/IOHIDDevice.h>

namespace cm1406 {

class CM1406I2CBus : public IOService {
public:
    bool start(IOService *provider) override;
    bool writeReg(uint8_t addr, const uint8_t *data, uint32_t len);
    bool readReg(uint8_t addr, uint16_t reg16, uint8_t *data, uint32_t len);
    bool probeAddr(uint8_t addr);
    uint64_t base() const { return base_; }
private:
    IOMemoryDescriptor *md_ = nullptr;
    volatile uint32_t *regs_ = nullptr;
    uint64_t base_ = 0;
    uint32_t irq_spi_ = 0;
    void setBase(uint64_t b, uint32_t spi);
    friend class CM1406Touchpad;
    friend class CM1406Touchscreen;
};

class CM1406Touchpad : public IOHIDDevice {
public:
    bool start(IOService *provider) override;
    void handleReport(const uint8_t *report, uint32_t length, uint32_t type = 0) override;
    uint8_t detectedAddr() const { return addr_; }
private:
    CM1406I2CBus *bus_ = nullptr;
    uint8_t addr_ = 0;
    bool readHidDescriptor();
};

class CM1406Touchscreen : public IOHIDDevice {
public:
    bool start(IOService *provider) override;
    void handleReport(const uint8_t *report, uint32_t length, uint32_t type = 0) override;
    uint8_t detectedAddr() const { return addr_; }
private:
    CM1406I2CBus *bus_ = nullptr;
    uint8_t addr_ = 0;
    bool readHidDescriptor();
};

}  // namespace cm1406
