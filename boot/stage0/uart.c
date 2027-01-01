/* SPDX-License-Identifier: MIT */
/* Registres 16550 (MT6577) : THR/RBR +0, IER/DLL +1, IIR +2, LCR +3, MCR +4, LSR +5.
 * Horloge baud = clk26m (26 MHz) : diviseur 13 -> 115200 bauds. */
#include "uart.h"

#define REG8(off) (*(volatile uint8_t *)(uintptr_t)(CM1406_UART0_BASE + (off)))

void cm1406_uart_init(void) {
    REG8(1) = 0x00;            /* IER off */
    REG8(3) = 0x80;            /* LCR : DLAB */
    REG8(0) = 13;              /* DLL : 26 MHz / (16*13) = 125000 ~ 115200 */
    REG8(1) = 0;
    REG8(3) = 0x03;            /* LCR : 8N1 */
    REG8(2) = 0x07;            /* FCR : FIFO on, clear */
    REG8(4) = 0x0B;            /* MCR : DTR RTS OUT2 */
}

void cm1406_uart_putc(char c) {
    if (c == '\n') cm1406_uart_putc('\r');
    while (!(REG8(5) & 0x20)) { /* LSR.THRE */
    }
    REG8(0) = (uint8_t)c;
}

void cm1406_uart_puts(const char *s) { while (*s) cm1406_uart_putc(*s++); }

void cm1406_uart_hex64(uint64_t v) {
    cm1406_uart_puts("0x");
    for (int i = 15; i >= 0; i--) {
        uint8_t nib = (uint8_t)((v >> (i * 4)) & 0xF);
        cm1406_uart_putc(nib < 10 ? (char)('0' + nib) : (char)('a' + nib - 10));
    }
}

void cm1406_uart_dec64(uint64_t v) {
    char buf[24];
    int i = 0;
    if (v == 0) { cm1406_uart_putc('0'); return; }
    while (v) { buf[i++] = (char)('0' + (v % 10)); v /= 10; }
    while (i--) cm1406_uart_putc(buf[i]);
}
