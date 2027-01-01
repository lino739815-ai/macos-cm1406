/* SPDX-License-Identifier: MIT */
/* ABI partagée noyau <-> userspace des pilotes CM1406 (schémas shm façon N1X). */
#pragma once
#include <stdint.h>
#include <stddef.h>

namespace cm1406 {

inline constexpr const char* kWifiShmName = "/cm1406_wifi";
inline constexpr const char* kAudioShmName = "/cm1406_audio";
inline constexpr uint32_t kWifiSpscCapacity = 256;

struct WifiCommand {
    uint32_t type;      /* enum WifiCmdType */
    uint32_t size;
    uint64_t a;
    uint64_t b;
    uint8_t payload[256];
};
enum WifiCmdType : uint32_t {
    kWifiCmdNone = 0, kWifiCmdScan = 1, kWifiCmdJoin = 2, kWifiCmdStatus = 3, kWifiCmdDisconnect = 4,
};

struct WifiEvent {
    uint32_t type;      /* enum WifiEventType */
    uint32_t size;
    uint8_t payload[512];
};
enum WifiEventType : uint32_t {
    kWifiEventNone = 0, kWifiEventScanResult = 1, kWifiEventLinkUp = 2, kWifiEventLinkDown = 3, kWifiEventError = 4,
};

/* Anneau SPSC simple (un producteur noyau, un consommateur userspace, et inverse). */
template <typename T, size_t N>
struct SpscRing {
    volatile uint32_t head = 0;  /* producteur */
    volatile uint32_t tail = 0;  /* consommateur */
    T entries[N];
    bool push(const T& v) {
        uint32_t h = head, t = tail;
        if (static_cast<uint32_t>(h - t) >= N) return false;
        entries[h % N] = v;
        __atomic_store_n(&head, h + 1, __ATOMIC_RELEASE);
        return true;
    }
    bool pop(T& out) {
        uint32_t t = tail, h = __atomic_load_n(const_cast<volatile uint32_t*>(&head), __ATOMIC_ACQUIRE);
        if (h == t) return false;
        out = entries[t % N];
        __atomic_store_n(&tail, t + 1, __ATOMIC_RELEASE);
        return true;
    }
    uint32_t size() const {
        uint32_t h = __atomic_load_n(const_cast<volatile uint32_t*>(&head), __ATOMIC_ACQUIRE);
        return h - tail;
    }
};

struct WifiShm {
    SpscRing<WifiCommand, kWifiSpscCapacity> cmds;   /* userspace -> noyau */
    SpscRing<WifiEvent, kWifiSpscCapacity> events;   /* noyau -> userspace */
};

struct AudioShm {
    /* PCM S16LE entrelacé stéréo 48 kHz, anneau d'octets simple. */
    volatile uint32_t head = 0;
    volatile uint32_t tail = 0;
    uint8_t buffer[1 << 18];
    bool push(const uint8_t* data, size_t len) {
        uint32_t h = head;
        size_t used = static_cast<size_t>(h - tail);
        if (len > sizeof(buffer) - used) return false;
        for (size_t i = 0; i < len; i++) buffer[(h + i) % sizeof(buffer)] = data[i];
        __atomic_store_n(&head, static_cast<uint32_t>(h + len), __ATOMIC_RELEASE);
        return true;
    }
    size_t pop(uint8_t* out, size_t maxlen) {
        uint32_t t = tail;
        uint32_t h = __atomic_load_n(const_cast<volatile uint32_t*>(&head), __ATOMIC_ACQUIRE);
        size_t avail = static_cast<size_t>(h - t);
        size_t n = avail < maxlen ? avail : maxlen;
        for (size_t i = 0; i < n; i++) out[i] = buffer[(t + i) % sizeof(buffer)];
        __atomic_store_n(&tail, static_cast<uint32_t>(t + n), __ATOMIC_RELEASE);
        return n;
    }
};

inline constexpr uint32_t kAudioSampleRate = 48000;
inline constexpr uint32_t kAudioChannels = 2;

}  // namespace cm1406
