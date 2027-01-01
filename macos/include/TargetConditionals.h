/* SPDX-License-Identifier: MIT */
/* Hôte Linux : on cible le noyau arm64e Darwin via nos headers, pas le SDK Apple. */
#pragma once
#define TARGET_OS_OSX 1
#define TARGET_OS_MAC 1
#define TARGET_OS_IPHONE 0
#define TARGET_OS_SIMULATOR 0
#define TARGET_CPU_ARM64 1
#define TARGET_CPU_X86_64 0
