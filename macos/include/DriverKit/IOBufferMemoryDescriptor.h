/* SPDX-License-Identifier: MIT */
#pragma once
#include "IOMemoryDescriptor.h"

class IOBufferMemoryDescriptor : public IOMemoryDescriptor {
public:
    static IOBufferMemoryDescriptor *inTaskWithOptions(void *task, IOOptionBits options, IOByteCount capacity);
    virtual void *getBytesNoCopy() = 0;
    virtual IOByteCount getCapacity() = 0;
};
