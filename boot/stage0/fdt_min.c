/* SPDX-License-Identifier: MIT */
#include "fdt_min.h"

#define FDT_MAGIC 0xd00dfeedu
#define TOK_BEGIN 1u
#define TOK_END_NODE 2u
#define TOK_PROP 3u
#define TOK_END 9u

static uint32_t rd32be(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}
static uint64_t rd64be(const uint8_t *p) {
    return ((uint64_t)rd32be(p) << 32) | rd32be(p + 4);
}
static uint32_t align4(uint32_t x) { return (x + 3) & ~3u; }

struct scan {
    const uint8_t *str_base;
    uint64_t mem_addr, mem_size;
    int have_mem;
    uint32_t cpu_count;
    int in_cpus;
    int depth_at_cpus;
};

/* Parcourt le bloc struct ; path suivi par profondeur (noms comparés au passage). */
static int scan(const void *fdt_ptr, struct scan *s) {
    const uint8_t *fdt = (const uint8_t *)fdt_ptr;
    if (rd32be(fdt) != FDT_MAGIC) return -1;
    /* En-tête FDT : magic(0), totalsize(4), off_dt_struct(8), off_dt_strings(12),
     * off_mem_rsv(16), version(20), last_comp(24), boot_cpuid(28),
     * size_dt_strings(32), size_dt_struct(36) */
    uint32_t off_struct = rd32be(fdt + 8);
    s->str_base = fdt + rd32be(fdt + 12);
    const uint8_t *p = fdt + off_struct;
    const uint8_t *end = p + rd32be(fdt + 36);
    int depth = 0;
    while (p + 4 <= end) {
        uint32_t tok = rd32be(p);
        p += 4;
        if (tok == TOK_BEGIN) {
            /* nom du nœud, terminé par \0, aligné 4 */
            const char *name = (const char *)p;
            const uint8_t *q = p;
            while (q < end && *q) q++;
            uint32_t nl = (uint32_t)(q - p) + 1;
            if (depth == 1 && nl == 5 && name[0] == 'c' && name[1] == 'p' && name[2] == 'u' && name[3] == 's') {
                s->in_cpus = 1;
                s->depth_at_cpus = depth;
            } else if (s->in_cpus && depth == s->depth_at_cpus + 1 && nl >= 5 &&
                       name[0] == 'c' && name[1] == 'p' && name[2] == 'u' && name[3] == '@') {
                s->cpu_count++;
            }
            depth++;
            p += align4(nl);
        } else if (tok == TOK_END_NODE) {
            depth--;
            if (s->in_cpus && depth < s->depth_at_cpus) s->in_cpus = 0;
        } else if (tok == TOK_PROP) {
            uint32_t len = rd32be(p);
            uint32_t nameoff = rd32be(p + 4);
            const uint8_t *val = p + 8;
            if (!s->have_mem && depth == 2) {
                const char *pname = (const char *)(s->str_base + nameoff);
                if (pname[0] == 'r' && pname[1] == 'e' && pname[2] == 'g' && pname[3] == 0 && len >= 16) {
                    /* #address-cells=2,#size-cells=2 au niveau racine (DTS MT8189) */
                    s->mem_addr = rd64be(val);
                    s->mem_size = rd64be(val + 8);
                    s->have_mem = 1;
                }
            }
            p += 8 + align4(len);
        } else if (tok == TOK_END) {
            break;
        }
        /* TOK_NOP : ignorer */
    }
    return 0;
}

int cm1406_fdt_memory(const void *fdt, uint64_t *addr_out, uint64_t *size_out) {
    struct scan s = {0};
    if (scan(fdt, &s) != 0 || !s.have_mem) return -1;
    *addr_out = s.mem_addr;
    *size_out = s.mem_size;
    return 0;
}

uint32_t cm1406_fdt_cpu_count(const void *fdt) {
    struct scan s = {0};
    if (scan(fdt, &s) != 0) return 0;
    return s.cpu_count;
}
