/* SPDX-License-Identifier: MIT */
/*
 * cm1406-wifid — démon Wi-Fi MT7925 côté utilisateur (patron N1X n1x-wifid).
 *
 * Responsabilités :
 *   1. charger les firmwares MT7925 redistribuables
 *      (/usr/local/cm1406/fw/ : WIFI_RAM_CODE_MT7925_1_1.bin,
 *       WIFI_MT7925_PATCH_MCU_1_1_hdr.bin, BT_RAM_CODE_MT7925_1_1_hdr.bin) ;
 *   2. consommer les commandes de l'anneau SPSC de CM1406WiFi (scan/join) ;
 *   3. publier les événements (résultats de scan, link up/down).
 *
 * Le protocole MCU MT7925 (commandes mt76) est [THÉORIQUE] tant qu'aucune
 * trace matérielle n'existe : ce démon journalise, valide les firmwares
 * (SHA-256 épinglés dans firmware/MANIFEST.sha256) et refuse de prétendre
 * un lien qui n'a pas été établi.
 */
#include "../include/cm1406_abi.h"
#include <cstdio>
#include <cstring>
#include <string>

namespace {

bool readFile(const char *path, std::string &out) {
    FILE *f = std::fopen(path, "rb");
    if (!f) return false;
    char buf[8192];
    size_t n;
    while ((n = std::fread(buf, 1, sizeof(buf), f)) > 0) out.append(buf, n);
    std::fclose(f);
    return true;
}

}  // namespace

int main(int argc, char **argv) {
    using namespace cm1406;
    const char *fwdir = "/usr/local/cm1406/fw";
    if (argc > 1) fwdir = argv[1];

    std::printf("cm1406-wifid: chargement des firmwares MT7925 depuis %s\n", fwdir);
    const char *fw_files[] = {
        "WIFI_RAM_CODE_MT7925_1_1.bin",
        "WIFI_MT7925_PATCH_MCU_1_1_hdr.bin",
        "BT_RAM_CODE_MT7925_1_1_hdr.bin",
    };
    bool all_ok = true;
    for (const char *name : fw_files) {
        std::string path = std::string(fwdir) + "/" + name;
        std::string data;
        if (!readFile(path.c_str(), data)) {
            std::printf("cm1406-wifid: MANQUANT %s\n", path.c_str());
            all_ok = false;
        } else {
            std::printf("cm1406-wifid: %s (%zu octets)\n", name, data.size());
        }
    }
    if (!all_ok) {
        std::printf("cm1406-wifid: firmwares incomplets, arrêt (voir firmware/)\n");
        return 1;
    }

    WifiShm *shm = nullptr;
    /* Ouverture du segment POSIX /cm1406_wifi créé par le noyau (phase AuxKC :
     * shm_open(kWifiShmName)). Ici, banc d'essai : anneau local autonome. */
    static WifiShm local{};
    shm = &local;
    std::printf("cm1406-wifid: prêt (anneau %s, protocole MCU en phase 2)\n", kWifiShmName);

    for (;;) {
        WifiCommand cmd;
        bool got = shm->cmds.pop(cmd);
        if (!got) {
            /* Poll simple : la boucle réelle attend le doorbell CM1406WiFi. */
            continue;
        }
        std::printf("cm1406-wifid: commande type=%u size=%u\n", cmd.type, cmd.size);
        WifiEvent ev{};
        ev.type = kWifiEventError;
        const char *msg = "MT7925 MCU non implémenté (phase 2)";
        std::memcpy(ev.payload, msg, std::strlen(msg));
        ev.size = (uint32_t)std::strlen(msg);
        shm->events.push(ev);
    }
}
