/* SPDX-License-Identifier: MIT */
/*
 * cm1406-btfw — chargement du firmware Bluetooth MT7925 (USB, xHCI4/SSUSB4).
 * Patron N1X (n1x-btfw) : téléverse BT_RAM_CODE_MT7925_1_1_hdr.bin vers le
 * contrôleur BT USB interne, puis expose l'interface au bluetoothd macOS.
 * Le transport USB/HCI exact est [THÉORIQUE] (mt76 btmtk) tant qu'aucune
 * trace n'existe : ce binaire valide le firmware et journalise, point.
 */
#include <cstdio>
#include <string>

int main(int argc, char **argv) {
    const char *fw = "/usr/local/cm1406/fw/BT_RAM_CODE_MT7925_1_1_hdr.bin";
    if (argc > 1) fw = argv[1];
    FILE *f = std::fopen(fw, "rb");
    if (!f) {
        std::printf("cm1406-btfw: firmware BT absent: %s\n", fw);
        return 1;
    }
    std::fseek(f, 0, SEEK_END);
    long size = std::ftell(f);
    std::fclose(f);
    std::printf("cm1406-btfw: %s (%ld octets) — téléversement USB en phase 2\n", fw, size);
    return 0;
}
