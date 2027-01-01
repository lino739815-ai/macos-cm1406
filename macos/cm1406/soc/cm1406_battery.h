/* SPDX-License-Identifier: MIT */
/* CM1406Battery — batterie SBS via le tunnel I2C cros_ec (addr 0x0F).
 * Registres SBS : Smart Battery System (ManufacturerAccess 0x00...).
 * Expose les propriétés lues pour AppleSmartBattery (phase AuxKC). */
#pragma once
#include <DriverKit/IOService.h>
#include "cm1406_ec.h"

namespace cm1406 {

class CM1406Battery : public IOService {
public:
    bool start(IOService *provider) override;
    bool readSbs(uint8_t reg, uint16_t *value);
    struct Info {
        uint16_t voltage_mv = 0, current_ma = 0, avg_time = 0;
        uint8_t relative_soc = 0, chargemode = 0;
        bool present = false;
    };
    Info readInfo();

private:
    CM1406EC *ec_ = nullptr;
    Info cached_{};
};

}  // namespace cm1406
