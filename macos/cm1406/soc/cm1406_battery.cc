/* SPDX-License-Identifier: MIT */
#include "cm1406_battery.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>

namespace cm1406 {

bool CM1406Battery::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    ec_ = static_cast<CM1406EC *>(provider);
    uint16_t v = 0;
    if (readSbs(0x09, &v)) {  // SBS Voltage (0x09)
        IOLog("CM1406Battery: SBS présent, tension=%u mV\n", v);
    } else {
        IOLogError("CM1406Battery: pas de réponse SBS @0x%02x via EC\n", kBatteryAddr);
    }
    cached_ = readInfo();
    registerService();
    return true;
}

bool CM1406Battery::readSbs(uint8_t reg, uint16_t *value) {
    if (!ec_ || !value) return false;
    uint8_t buf[2] = {0};
    if (!ec_->i2cTunnelRead(kBatteryAddr, reg, buf, 2)) return false;
    *value = (uint16_t)buf[0] | ((uint16_t)buf[1] << 8);
    return true;
}

CM1406Battery::Info CM1406Battery::readInfo() {
    Info i;
    uint16_t v = 0;
    i.present = readSbs(0x09, &v); i.voltage_mv = v;          // 0x09 Voltage
    if (readSbs(0x0A, &v)) i.current_ma = v;                  // 0x0A Current
    if (readSbs(0x0D, &v)) i.relative_soc = (uint8_t)(v & 0xFF);  // 0x0D RelativeStateOfCharge
    if (readSbs(0x03, &v)) i.chargemode = (uint8_t)((v >> 8) & 0xFF);  // 0x03 ChargingMode (partiel)
    return i;
}

}  // namespace cm1406
