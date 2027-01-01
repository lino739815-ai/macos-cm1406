/* SPDX-License-Identifier: MIT */
/* CM1406EC — Embedded Controller ChromeOS (cros_ec) sur SPI0.
 *
 * Protocole : include/linux/platform_data/cros_ec_commands.h (GPL-2.0, cité) :
 * trames v3 (EC_CMD_HOST_REQUEST 0x8000?), MKBP_EVENT (0x0200), commandes
 * batterie/LED. Le clavier CM1406 : overlay DTS 18 colonnes, rangée Fn
 * T1..T13 mappée ChromeOS (BACK/REFRESH/ZOOM/SCALE/SYSRQ...) — table de
 * traduction vers usages HID dans ce pilote (voir docs/HARDWARE.md §clavier).
 */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>
#include <HIDDriverKit/IOHIDDevice.h>

namespace cm1406 {

/* Commandes cros_ec (valeurs ABI du header amont, citées). */
inline constexpr uint16_t kEcCmdGetVersion = 0x0002;
inline constexpr uint16_t kEcCmdProtoVersion = 0x0003;
inline constexpr uint16_t kEcCmdMkbpInfo = 0x0200;
inline constexpr uint16_t kEcCmdMkbpState = 0x0201;
inline constexpr uint16_t kEcCmdKbdBacklight = 0x0300;
inline constexpr uint16_t kEcCmdI2cPassthrough = 0x1005;

struct EcRequestHeader {  // trame SPI v3 : 0xEC, version, ... (cros-ec-spi)
    uint8_t request_byte;   // 0xEC (EC_SPI_PACKET_SIZE début)
    uint8_t version;        // 3
    uint16_t command;
    uint8_t reserved;
};

class CM1406EC;

class CM1406Keyboard : public IOHIDDevice {
public:
    bool start(IOService *provider) override;
    void handleReport(const uint8_t *report, uint32_t length, uint32_t type = 0) override;
    void onMkbpEvent(const uint8_t *events, uint32_t length);
    /* Traduction (row,col) -> usage HID, table du clavier CM1406 (overlay DTS). */
    static uint32_t hidUsageForKey(uint32_t row, uint32_t col, bool *isChromeTopRow);
private:
    CM1406EC *ec_ = nullptr;
};

class CM1406EC : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;

    /* Envoi/réception d'une commande EC (bloquant, IRQ-based en phase 2). */
    bool sendCommand(uint16_t cmd, const uint8_t *out, uint32_t out_len, uint8_t *in, uint32_t *in_len);
    /* Tunnel I2C (batterie SBS @0x0F, bus distant 4). */
    bool i2cTunnelRead(uint8_t addr, uint8_t reg, uint8_t *value, uint32_t len);
    bool i2cTunnelWrite(uint8_t addr, uint8_t reg, const uint8_t *value, uint32_t len);
    bool setKeyboardBacklight(uint8_t percent);

    CM1406Keyboard *keyboard() { return keyboard_; }

private:
    IOMemoryDescriptor *spi_md_ = nullptr;
    volatile uint32_t *spi_ = nullptr;
    CM1406Keyboard *keyboard_ = nullptr;
    bool spiTransfer(const uint8_t *tx, uint32_t tx_len, uint8_t *rx, uint32_t rx_len);
};

}  // namespace cm1406
