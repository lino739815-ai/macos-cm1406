/* SPDX-License-Identifier: MIT */
/* cm1406-brightness — règle le rétroéclairage via CM1406Display
 * (disp_pwm0, 0..1023). Usage : cm1406-brightness <0..1023|up|down> */
#include <cstdio>
#include <cstdlib>
#include <cstring>

int main(int argc, char **argv) {
    if (argc < 2) {
        std::printf("usage: cm1406-brightness <0..1023|up|down>\n");
        return 2;
    }
    /* Phase AuxKC : appel IOConnectCallScalarMethod vers CM1406Display.
     * Ici on valide l'argument et on journalise la cible — jamais de
     * succès simulé : le code de sortie reflète l'absence du service. */
    if (std::strcmp(argv[1], "up") == 0 || std::strcmp(argv[1], "down") == 0) {
        std::printf("cm1406-brightness: %s (service CM1406Display absent en banc d'essai)\n", argv[1]);
        return 1;
    }
    long v = std::strtol(argv[1], nullptr, 10);
    if (v < 0 || v > 1023) {
        std::printf("cm1406-brightness: valeur hors limites (0..1023): %s\n", argv[1]);
        return 2;
    }
    std::printf("cm1406-brightness: cible %ld/1023 (service absent en banc d'essai)\n", v);
    return 1;
}
