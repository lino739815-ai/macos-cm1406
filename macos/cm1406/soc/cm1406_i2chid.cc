/* SPDX-License-Identifier: MIT */
#include "cm1406_i2chid.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>
#include <string.h>

/* Registres I2C MT8188/mt65xx (i2c-mt65xx.c, cité) : offsets [THÉORIQUE]. */
enum {
    I2C_CON = 0x00, I2C_TIEN = 0x04, I2C_RST = 0x08, I2C_DELAY = 0x10,
    I2C_DATA_PORT = 0x20, I2C_INTR_STAT = 0x24, I2C_INTR_MASK = 0x28,
    I2C_ADDR_REG = 0x34, I2C_DATA_LEN = 0x38, I2C_TRANS_LEN = 0x3C,
    I2C_TRANS_AC_TIM = 0x40, I2C_HS = 0x44, I2C_CLOCK_DIV = 0x48,
};
enum { I2C_CON_EN = 1u << 15, I2C_DATA_CMD_WR = 1u << 9, I2C_DATA_CMD_RD = 1u << 8 };

namespace cm1406 {

void CM1406I2CBus::setBase(uint64_t b, uint32_t spi) { base_ = b; irq_spi_ = spi; }

bool CM1406I2CBus::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    if (base_ == 0) return false;
    md_ = IOMemoryDescriptor::withPhysicalAddress(base_, 0x1000);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406I2CBus @0x%llx mapping échoué\n", (unsigned long long)base_); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;
    regs_[I2C_CON / 4] = I2C_CON_EN;
    regs_[I2C_CLOCK_DIV / 4] = 4;  // ~400 kHz @26 MHz [THÉORIQUE, i2c-mt65xx]
    return true;
}

bool CM1406I2CBus::writeReg(uint8_t addr, const uint8_t *data, uint32_t len) {
    if (!regs_ || !data || len == 0 || len > 64) return false;
    for (uint32_t i = 0; i < len; i++) regs_[I2C_DATA_PORT / 4] = data[i];
    regs_[I2C_ADDR_REG / 4] = addr;
    regs_[I2C_DATA_LEN / 4] = len;
    regs_[I2C_TRANS_LEN / 4] = len;
    regs_[I2C_CON / 4] = I2C_CON_EN | I2C_DATA_CMD_WR | (1u << 14);
    for (int i = 0; i < 100000; i++) if (regs_[I2C_INTR_STAT / 4] & 1u) break;
    return (regs_[I2C_INTR_STAT / 4] & 1u) != 0;
}

bool CM1406I2CBus::readReg(uint8_t addr, uint16_t reg16, uint8_t *data, uint32_t len) {
    if (!regs_ || !data || len == 0 || len > 64) return false;
    uint8_t sub[2] = {(uint8_t)(reg16 & 0xFF), (uint8_t)(reg16 >> 8)};
    for (uint32_t i = 0; i < 2; i++) regs_[I2C_DATA_PORT / 4] = sub[i];
    regs_[I2C_ADDR_REG / 4] = addr;
    regs_[I2C_DATA_LEN / 4] = 2;
    regs_[I2C_TRANS_LEN / 4] = len;
    regs_[I2C_CON / 4] = I2C_CON_EN | I2C_DATA_CMD_RD | (1u << 14);
    for (int i = 0; i < 100000; i++) if (regs_[I2C_INTR_STAT / 4] & 1u) break;
    if (!(regs_[I2C_INTR_STAT / 4] & 1u)) return false;
    for (uint32_t i = 0; i < len; i++) data[i] = (uint8_t)regs_[I2C_DATA_PORT / 4];
    return true;
}

bool CM1406I2CBus::probeAddr(uint8_t addr) {
    uint8_t dummy[1] = {0};
    return readReg(addr, 0x0001, dummy, 1) || writeReg(addr, dummy, 1);
}

/* --- Touchpad --- */
bool CM1406Touchpad::start(IOService *provider) {
    bus_ = static_cast<CM1406I2CBus *>(provider);
    if (!bus_) return false;
    const uint8_t candidates[] = {kTrackpadPixartAddr, kTrackpadElanAddr};
    for (uint8_t a : candidates) {
        if (bus_->probeAddr(a)) { addr_ = a; break; }
    }
    if (!addr_) { IOLogError("CM1406Touchpad: ni @0x15 ni @0x2C ne répond\n"); return false; }
    IOLog("CM1406Touchpad: détecté @0x%02x (I2C7)\n", addr_);
    readHidDescriptor();
    return IOHIDDevice::start(provider);
}

bool CM1406Touchpad::readHidDescriptor() {
    uint8_t hdr[4] = {0};  // HID_DESC_REGISTER (0x0001) : len u16 + report type
    if (!bus_->readReg(addr_, 0x0001, hdr, 4)) return false;
    uint32_t dlen = (uint32_t)hdr[0] | ((uint32_t)hdr[1] << 8);
    IOLog("CM1406Touchpad: descripteur HID %u octets\n", dlen);
    return dlen > 0;
}

void CM1406Touchpad::handleReport(const uint8_t *report, uint32_t length, uint32_t) {
    /* Rapport PTP brut : traduction souris en phase AuxKC (patron N1XI2CHID).
     * Ici on journalise la forme pour valider le branchement IRQ GPIO125. */
    IOLog("CM1406Touchpad: rapport %u octets (PTP)\n", length);
    (void)report;
}

/* --- Tactile --- */
bool CM1406Touchscreen::start(IOService *provider) {
    bus_ = static_cast<CM1406I2CBus *>(provider);
    if (!bus_) return false;
    const uint8_t candidates[] = {kTouchscreenElanAddr, kTouchscreenParadeAddr};
    for (uint8_t a : candidates) {
        if (bus_->probeAddr(a)) { addr_ = a; break; }
    }
    if (!addr_) { IOLogError("CM1406Touchscreen: ni elan@0x10 ni parade@0x24\n"); return false; }
    IOLog("CM1406Touchscreen: détecté @0x%02x (I2C4)\n", addr_);
    readHidDescriptor();
    return IOHIDDevice::start(provider);
}

bool CM1406Touchscreen::readHidDescriptor() {
    uint8_t hdr[4] = {0};
    if (!bus_->readReg(addr_, 0x0001, hdr, 4)) return false;
    uint32_t dlen = (uint32_t)hdr[0] | ((uint32_t)hdr[1] << 8);
    IOLog("CM1406Touchscreen: descripteur HID %u octets\n", dlen);
    return dlen > 0;
}

void CM1406Touchscreen::handleReport(const uint8_t *report, uint32_t length, uint32_t) {
    IOLog("CM1406Touchscreen: rapport tactile %u octets\n", length);
    (void)report;
}

}  // namespace cm1406
