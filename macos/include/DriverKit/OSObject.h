/* SPDX-License-Identifier: MIT */
/* Sous-ensemble DriverKit suffisant pour compiler les pilotes CM1406
 * hors Xcode (même approche que macos_n1x). Aucun code Apple copié. */
#pragma once
#include <stdint.h>
#include <stddef.h>

class OSObject {
public:
    virtual ~OSObject() {}
    virtual void retain() {}
    virtual void release() {}
    virtual bool serialize() { return false; }
};

class OSDictionary;
class OSString;
class OSNumber;
class OSData;
class OSArray;

using IOReturn = int32_t;
constexpr IOReturn kIOReturnSuccess = 0;
constexpr IOReturn kIOReturnError = 1;
constexpr IOReturn kIOReturnTimeout = 2;
constexpr IOReturn kIOReturnNoDevice = 3;
constexpr IOReturn kIOReturnUnsupported = 4;
constexpr IOReturn kIOReturnBusy = 5;

typedef uint32_t IOOptionBits;
typedef uint64_t IOByteCount;
typedef uint64_t IOPhysicalAddress;
typedef uint64_t IOVirtualAddress;
