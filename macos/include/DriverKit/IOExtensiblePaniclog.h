/* SPDX-License-Identifier: MIT */
#pragma once
#include <TargetConditionals.h>
extern "C" void cm1406_kprintf(const char *fmt, ...);
#define IOLog(...) cm1406_kprintf(__VA_ARGS__)
#define IOLogInfo(...) IOLog(__VA_ARGS__)
#define IOLogError(...) IOLog("CM1406 ERR: " __VA_ARGS__)
#define PANIC(...) do { IOLog("PANIC: " __VA_ARGS__); __builtin_trap(); } while (0)
