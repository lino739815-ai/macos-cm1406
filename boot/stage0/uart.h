/* SPDX-License-Identifier: MIT */
/* UART0 MT8189 (serial@11001000, compatible 16550/mt6577) : console stage0. */
#pragma once
#include <stdint.h>
#define CM1406_UART0_BASE 0x11001000ull
void cm1406_uart_init(void);
void cm1406_uart_putc(char c);
void cm1406_uart_puts(const char *s);
void cm1406_uart_hex64(uint64_t v);
void cm1406_uart_dec64(uint64_t v);
