/* stage0 — minimal, allocation-free log buffer.
 *
 * Format (MMAC1, see docs/ARCHITECTURE.md §4):
 *
 *   MMAC1 stage0
 *   key=value
 *   ...
 *   END
 *
 * Only ASCII, one "key=value" per line, so that a human reading a UART capture or a
 * pstore dump can parse it without tooling.
 */
#pragma once

#include <stddef.h>
#include <stdint.h>

void log_init(char *buffer, size_t capacity);
void log_raw(const char *text);
void log_kv_str(const char *key, const char *value);
void log_kv_hex(const char *key, uint64_t value);
void log_kv_dec(const char *key, uint64_t value);
void log_end(void);

const char *log_data(void);
size_t log_len(void);
int log_overflowed(void);
