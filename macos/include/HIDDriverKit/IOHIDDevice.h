/* SPDX-License-Identifier: MIT */
#pragma once
#include <DriverKit/IOService.h>

class IOReportDescriptor;
class IOHIDDevice : public IOService {
public:
    virtual bool start(IOService *provider) override;
    virtual void handleReport(const uint8_t *report, uint32_t length, uint32_t type = 0) = 0;
    virtual bool setReport(const uint8_t *report, uint32_t length) { (void)report; (void)length; return false; }
};
