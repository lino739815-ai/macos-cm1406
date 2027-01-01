/* SPDX-License-Identifier: MIT */
#pragma once
#include "OSObject.h"

class IOService;
class IOMemoryDescriptor;
class IORegistryEntry;

class IOService : public OSObject {
public:
    IOService() = default;
    ~IOService() override = default;

    virtual bool init(OSDictionary *props = nullptr);
    virtual bool start(IOService *provider);
    virtual void stop(IOService *provider);
    virtual bool finalize(IOOptionBits options);
    virtual IOReturn free();

    void attach(IOService *provider);
    IOService *getProvider() const { return provider_; }
    void registerService(IOOptionBits options = 0);
    bool attachToParent(IOService *parent, const char *plane);

    IOReturn setProperty(const char *key, OSObject *value);
    OSObject *getProperty(const char *key);
    void setProvider(IOService *p) { provider_ = p; }

    static void *operator new(unsigned long size);
    static void operator delete(void *ptr);

private:
    IOService *provider_ = nullptr;
};

class IOInterruptEventSource;
typedef void (*IOInterruptCallback)(OSObject *target, IOInterruptEventSource *src, int count);
