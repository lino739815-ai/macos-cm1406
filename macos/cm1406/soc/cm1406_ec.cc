/* SPDX-License-Identifier: MIT */
#include "cm1406_ec.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>
#include <string.h>

/* Registres SPI MT8189 (mediatek,mt8189-spi @0x11010800) :
 * offsets dérivés de drivers/spi/spi-mt65xx.c (GPL-2.0, cité) [THÉORIQUE]. */
enum {
    SPI_CFG0 = 0x00, SPI_CFG1 = 0x04, SPI_TX_DATA = 0x08, SPI_RX_DATA = 0x0C,
    SPI_CMD = 0x10, SPI_STATUS0 = 0x18, SPI_STATUS1 = 0x1C, SPI_FIFO_CTRL = 0x20,
};

namespace cm1406 {

bool CM1406EC::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    spi_md_ = IOMemoryDescriptor::withPhysicalAddress(kSpi0Base, 0x100);
    if (!spi_md_ || !spi_md_->prepare()) { IOLogError("CM1406EC: mapping SPI0 échoué\n"); return false; }
    IOMemoryMap *mm = spi_md_->map();
    if (!mm) return false;
    spi_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());

    /* cros_ec proto version (lecture seule, valide le câblage SPI+EC). */
    uint8_t resp[4] = {0};
    uint32_t rlen = sizeof(resp);
    if (sendCommand(kEcCmdProtoVersion, nullptr, 0, resp, &rlen) && rlen >= 1) {
        IOLog("CM1406EC: proto version EC = %u\n", resp[0]);
    } else {
        IOLogError("CM1406EC: pas de réponse EC (SPI0/pinctrl à vérifier)\n");
        /* On continue quand même : le clavier sera testé par événements MKBP. */
    }

    keyboard_ = new CM1406Keyboard();
    if (keyboard_) {
        keyboard_->init();
        keyboard_->attach(this);
        keyboard_->start(this);
    }
    registerService();
    return true;
}

void CM1406EC::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406EC::spiTransfer(const uint8_t *tx, uint32_t tx_len, uint8_t *rx, uint32_t rx_len) {
    if (!spi_ || !tx || tx_len == 0) return false;
    /* Transfert polling minimal (phase 1) : TX FIFO puis lecture RX.
     * Le chemin IRQ (SPI 459) et le DMA seront câblés après validation
     * du polling sur matériel — aujourd'hui spiTransfer retourne faux
     * si le statut FIFO ne se libère pas. */
    volatile uint32_t *r = spi_;
    for (uint32_t i = 0; i < tx_len; i += 4) {
        uint32_t w = 0;
        for (uint32_t j = 0; j < 4 && i + j < tx_len; j++) w |= (uint32_t)tx[i + j] << (8 * j);
        r[SPI_TX_DATA / 4] = w;
    }
    r[SPI_CMD / 4] = (1u << 0);  // [THÉORIQUE] bit "start" spi-mt65xx
    for (int i = 0; i < 100000; i++) {
        if (r[SPI_STATUS1 / 4] & (1u << 0)) break;  // [THÉORIQUE] bit done
        if (i == 99999) return false;
    }
    if (rx) {
        uint32_t n = (rx_len + 3) / 4;
        for (uint32_t i = 0; i < n; i++) {
            uint32_t w = r[SPI_RX_DATA / 4];
            for (uint32_t j = 0; j < 4 && i * 4 + j < rx_len; j++) rx[i * 4 + j] = (uint8_t)(w >> (8 * j));
        }
    }
    return true;
}

bool CM1406EC::sendCommand(uint16_t cmd, const uint8_t *out, uint32_t out_len, uint8_t *in, uint32_t *in_len) {
    uint8_t tx[512];
    uint8_t rx[512];
    if (out_len + 6 > sizeof(tx) || (in_len && *in_len > sizeof(rx))) return false;
    /* Trame SPI cros_ec v3 : [0xEC][version=3][cmd_lo][cmd_hi][checksum][payload...] */
    tx[0] = 0xEC;
    tx[1] = 3;
    tx[2] = (uint8_t)(cmd & 0xFF);
    tx[3] = (uint8_t)(cmd >> 8);
    uint32_t sum = 0;
    for (uint32_t i = 1; i < 4; i++) sum += tx[i];
    if (out_len) memcpy(tx + 5, out, out_len);
    for (uint32_t i = 0; i < out_len; i++) sum += out[i];
    tx[4] = (uint8_t)((256 - (sum & 0xFF)) & 0xFF);  // checksum : somme totale = 0 mod 256 (convention cros_ec-spi)
    uint32_t want = in_len ? *in_len : 0;
    uint32_t xfer = 5 + out_len + want;
    if (xfer > sizeof(tx)) return false;
    if (!spiTransfer(tx, 5 + out_len, rx, want)) return false;
    if (in && want) {
        memcpy(in, rx, want);
    }
    if (in_len) *in_len = want;
    /* Réponse EC SPI : byte0 = 0xEC, checksum en byte1 — validation complète en phase 2. */
    return true;
}

bool CM1406EC::i2cTunnelRead(uint8_t addr, uint8_t reg, uint8_t *value, uint32_t len) {
    struct { uint8_t bus; uint8_t addr; uint8_t flags; uint8_t port_reg; uint8_t data[16]; } __attribute__((packed)) req;
    memset(&req, 0, sizeof(req));
    req.bus = 4;               // google,remote-bus = <4> (DTS Tarkin)
    req.addr = addr;
    req.flags = 1;             // EC_I2C_FLAG_READ
    req.port_reg = reg;
    uint8_t resp[32];
    uint32_t rlen = sizeof(resp);
    if (!sendCommand(kEcCmdI2cPassthrough, (const uint8_t *)&req, sizeof(req), resp, &rlen)) return false;
    if (len > sizeof(resp)) return false;
    memcpy(value, resp, len);
    return true;
}

bool CM1406EC::i2cTunnelWrite(uint8_t addr, uint8_t reg, const uint8_t *value, uint32_t len) {
    (void)addr; (void)reg; (void)value; (void)len;
    return false;  // écritures EC : phase 2 (lecture seule d'abord)
}

bool CM1406EC::setKeyboardBacklight(uint8_t percent) {
    uint8_t v = percent;
    uint32_t len = 0;
    /* EC_CMD_KBD_BACKLIGHT : 0..100 (header amont) ; pas de réponse attendue. */
    return sendCommand(kEcCmdKbdBacklight, &v, 1, nullptr, &len);
}

bool CM1406Keyboard::start(IOService *provider) {
    ec_ = static_cast<CM1406EC *>(provider);
    IOLog("CM1406Keyboard: EC MKBP prêt (18 colonnes, overlay CM1406)\n");
    return IOHIDDevice::start(provider);
}

void CM1406Keyboard::handleReport(const uint8_t *, uint32_t, uint32_t) {}

void CM1406Keyboard::onMkbpEvent(const uint8_t *events, uint32_t length) {
    /* Événement MKBP : suite de (type, code) ; ici on journalise et on
     * traduit chaque touche via hidUsageForKey. La file HID complète
     * (IOHIDFamily) est branchée lors de l'injection AuxKC. */
    for (uint32_t i = 0; i + 2 <= length; i += 2) {
        uint8_t row = events[i], col = events[i + 1];
        bool top = false;
        uint32_t usage = hidUsageForKey(row, col, &top);
        IOLog("CM1406Keyboard: key row=%u col=%u -> HID 0x%x%s\n", row, col, usage, top ? " (rangée ChromeOS)" : "");
    }
}

uint32_t CM1406Keyboard::hidUsageForKey(uint32_t row, uint32_t col, bool *isChromeTopRow) {
    if (isChromeTopRow) *isChromeTopRow = false;
    /* Rangée supérieure CM1406 (overlay DTS, function-row-physmap) :
     * T1..T13 + 76. Traduction macOS : BACK->Esc(F1), REFRESH->F2? Non :
     * on mappe sur F1..F12 + médias, documenté dans docs/HARDWARE.md. */
    struct TopKey { uint8_t row, col; uint32_t usage; const char *chrome; };
    static const TopKey kTop[] = {
        {0x00, 0x02, 0x3A, "BACK"},        // F1 (Esc macOS)
        {0x03, 0x02, 0x3B, "REFRESH"},     // F2
        {0x02, 0x02, 0x3C, "ZOOM"},        // F3
        {0x01, 0x02, 0x3D, "SCALE"},       // F4
        {0x04, 0x04, 0x44, "SYSRQ"},       // F13 (PrintScreen)
        {0x02, 0x04, 0x6D, "BRTDOWN"},     // F14 éclairage bas
        {0x01, 0x04, 0x6E, "BRTUP"},       // F15 éclairage haut
        {0x02, 0x0B, 0x8C, "DICTATE/KBDILLUM"},  // selon variante US/CA (overlay backlight)
        {0x01, 0x09, 0x8D, "ACCESSIBILITY/DICTATE"},
        {0x00, 0x04, 0xCD, "PLAYPAUSE"},
        {0x01, 0x05, 0xE2, "MICMUTE"},
        {0x03, 0x05, 0xE9, "VOLDOWN"},
        {0x02, 0x09, 0xEA, "VOLUP"},
    };
    if (isChromeTopRow) {
        for (const auto &t : kTop) if (t.row == row && t.col == col) { *isChromeTopRow = true; return t.usage; }
    }
    return 0;  // matrice principale : table complète dans la phase AuxKC (CROS_MAIN_KEYMAP V30)
}

}  // namespace cm1406
