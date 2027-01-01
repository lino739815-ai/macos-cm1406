/* SPDX-License-Identifier: MIT */
#pragma once
#include "IOService.h"

class IOMemoryDescriptor;
struct IOExternalMethodDispatch {
    void *function;
    uint32_t reservedSize;
    uint32_t scalarInputCount;
    uint32_t scalarOutputCount;
    uint64_t checkScalarInputCount;
    uint64_t checkStructureInputSize;
    uint64_t checkStructureOutputSize;
};

class IOUserClient : public IOService {
public:
    virtual bool initWithTask(void *task, void *securityToken, uint32_t type) { (void)task; (void)securityToken; (void)type; return true; }
    virtual IOReturn externalMethod(uint32_t selector, const void *args, uint32_t len, void *ret, uint32_t *retLen) { (void)selector; (void)args; (void)len; (void)ret; (void)retLen; return kIOReturnUnsupported; }
};
