/* SPDX-License-Identifier: MIT */
/* SHA-256 (FIPS 180-4) freestanding minimal pour stage0 : vérifie
 * l'intégrité du bundle XNU avant tout saut, sans dépendance externe. */
#pragma once
#include <stdint.h>
#include <stddef.h>

struct sha256_ctx {
    uint32_t state[8];
    uint64_t bitlen;
    uint8_t data[64];
    uint32_t datalen;
};

void sha256_init(struct sha256_ctx *ctx);
void sha256_update(struct sha256_ctx *ctx, const uint8_t *data, size_t len);
void sha256_final(struct sha256_ctx *ctx, uint8_t hash[32]);
