/* stage0 — the smallest FDT reader needed to answer four questions.
 *
 * It is NOT a general device tree library: it walks the structure block once, looks for
 * nodes whose "compatible" contains a substring, and returns that node's first "reg"
 * entry plus its first compatible string. That is enough for /memory,
 * interrupt-controller, serial and reserved-memory/ramoops.
 *
 * The full-featured parser used on the host side is tools/device-tree/fdt.py.
 */
#pragma once

#include <stdint.h>

struct fdt_match {
    uint64_t reg_base;
    uint64_t reg_size;
    int has_reg;
    const char *compatible; /* points into the blob; NUL-terminated there */
};

/* 1 when the blob looks like a valid FDT (magic + version + bounds). */
int fdt_ok(const void *blob, uint32_t available);

/* Search a node whose "compatible" list contains `needle` (substring match).
 * Returns 1 on success and fills `out` (out may be NULL). */
int fdt_find(const void *blob, const char *needle, struct fdt_match *out);

/* Copy the root "model" string into `dst` (NUL-terminated, truncated). Returns 1 if found. */
int fdt_model(const void *blob, char *dst, uint32_t dst_size);

/* Bus cell counts of the root node ("#address-cells"/"#size-cells", default 2/2). */
void fdt_root_cells(const void *blob, uint32_t *address_cells, uint32_t *size_cells);

/* A simple-framebuffer describing node, as depthcharge may pass to the kernel
 * (compatible "simplefb", or a node named "framebuffer@...") so the display it
 * already initialised stays usable before any DRM driver loads. */
struct fdt_framebuffer {
    uint64_t reg_base;
    uint64_t reg_size;
    uint32_t width;
    uint32_t height;
    uint32_t stride; /* "line-length" property, bytes per line */
    char format[16]; /* "format" property, e.g. "x8r8g8b8" ("" if absent) */
    int has_reg;
    int has_size; /* width/height/stride all present and non-zero */
};

/* Find the first simplefb/framebuffer node. Returns 1 and fills *out if found. */
int fdt_framebuffer(const void *blob, struct fdt_framebuffer *out);
