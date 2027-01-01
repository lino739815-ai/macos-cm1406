/* SPDX-License-Identifier: MIT */
#pragma once
#include "OSObject.h"
#include "IOMemoryDescriptor.h"

class IODMACommand : public OSObject {
public:
    enum Direction { kWrite = 0, kRead = 1 };
    static IODMACommand *withSpecification(Direction dir, uint64_t maxSeg);
    virtual IOReturn prepare(IOMemoryDescriptor *md, IOOptionBits options, uint64_t offset, IOByteCount len, uint64_t *iova) = 0;
    virtual IOReturn generate64(IODMACommand *next, uint64_t *iova, IOByteCount *segLen, uint32_t segCount) = 0;
    virtual void complete() = 0;
};
