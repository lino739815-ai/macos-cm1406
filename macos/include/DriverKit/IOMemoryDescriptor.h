/* SPDX-License-Identifier: MIT */
#pragma once
#include "OSObject.h"

class IOMemoryMap : public OSObject {
public:
    virtual void *getVirtualAddress() = 0;
    virtual uint64_t getPhysicalAddress(IOByteCount offset = 0) = 0;
    virtual IOByteCount getLength() = 0;
    virtual IOReturn flushCache() { return kIOReturnSuccess; }
};

enum {
    kIOMemoryMapWiringsMask = 0x000000ff,
    kIOMemoryMapDefault = 0,
};

class IOMemoryDescriptor : public OSObject {
public:
    static IOMemoryDescriptor *withPhysicalAddress(IOPhysicalAddress addr, IOByteCount length, IOOptionBits options = 0);
    static IOMemoryDescriptor *withAddress(void *addr, IOByteCount length, IOOptionBits options = 0);
    virtual bool prepare(IOOptionBits options = 0) = 0;
    virtual bool complete(IOOptionBits options = 0) = 0;
    virtual IOMemoryMap *map(IOOptionBits options = 0) = 0;
    virtual IOPhysicalAddress getPhysicalAddress() = 0;
    virtual IOByteCount getLength() = 0;
    virtual IOReturn readBytes(IOByteCount offset, void *dest, IOByteCount length) = 0;
    virtual IOReturn writeBytes(IOByteCount offset, const void *src, IOByteCount length) = 0;
};
