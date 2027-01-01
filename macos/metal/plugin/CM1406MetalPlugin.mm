// SPDX-License-Identifier: MIT
/*
 * CM1406Metal — plugin Metal pour Mali-G57 : STUB HONNÊTE.
 *
 * Il n'existe aucun backend Metal public pour un GPU Mali (l'ISA Valhall
 * n'est connue que par le reverse engineering Linux Panfrost/Panthor).
 * Le projet macos_n1x a pu écrire NVMetal parce que NVIDIA publie ses
 * pilotes ouverts (open-gpu-kernel-modules, MIT) ET que la doc des SM
 * Blackwell est accessible ; rien d'équivalent n'existe côté ARM Mali.
 *
 * Ce plugin fait donc LA seule chose correcte : refuser proprement,
 * journaliser BLOCKED, et laisser WindowServer retomber sur le chemin
 * framebuffer linéaire (ou échouer visiblement, jamais silencieusement).
 * Voir docs/GRAPHICS.md pour l'analyse complète.
 */
#import <Foundation/Foundation.h>
#include <Metal/Metal.h>
#include <cstdio>

namespace cm1406 {

static bool g_logged = false;

static void logBlockedOnce() {
    if (g_logged) return;
    g_logged = true;
    std::fprintf(stderr,
        "[CM1406Metal] BLOCKED: aucun device Metal pour Mali-G57 "
        "(arm,mali-valhall-jm). Fallback framebuffer lineaire uniquement.\n");
}

}  // namespace cm1406

/* Point d'entrée du plugin : retourne nil (pas de device) de façon déterministe. */
extern "C" id<MTLDevice> CM1406CreateMetalDevice(void) {
    cm1406::logBlockedOnce();
    return nil;
}
