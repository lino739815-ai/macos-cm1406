/* SPDX-License-Identifier: MIT */
/* Lecteur FDT minimal pour stage0 : récupère /memory (addr,size) et
 * compte les CPUs depuis le DTB fourni par depthcharge. Lecture seule. */
#pragma once
#include <stdint.h>
#include <stddef.h>

/* Retourne 0 si /memory@... trouvé (premier couple addr/size lu). */
int cm1406_fdt_memory(const void *fdt, uint64_t *addr_out, uint64_t *size_out);
/* Nombre de nœuds cpu@N sous /cpus (0 si absent). */
uint32_t cm1406_fdt_cpu_count(const void *fdt);
