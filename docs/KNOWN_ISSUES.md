# KNOWN_ISSUES — CM1406

| Sujet | État | Détail |
|---|---|---|
| Bureau macOS | BLOCKED | Aucun Metal pour Mali-G57 ; framebuffer linéaire seul candidat (V4) |
| Premier boot XNU | INCONNU | Aucun journal matériel à ce jour ; stage0 sonde en attente |
| eMMC écriture | REFUSÉ par conception | Pilote lecture seule phase 1 ; installeur USB uniquement |
| EDID panneau | INCONNU | Timings absents du DTS ; lecture AUX au premier boot |
| Tactile/pavé | VARIANTE | Elan/Parade (tactile) et PixArt/Elan (pavé) selon SKU : sondage obligatoire |
| Clavier | VARIANTE | Overlays US vs CA-FR (18 colonnes) : détection requise |
| Wi-Fi MT7925 | DEVELOPMENT | Protocole MCU non prouvé ; WPA2 visé avant WPA3 |
| Audio | DEVELOPMENT | RT5650 phase 1 (sortie) ; micro/DMIC phase 2 ; registres à revérifier |
| HDMI/DP externe | RESEARCH | Bridge IT61620 non initialisé en phase 1 ; pas de hotplug |
| Secure Enclave | NOT POSSIBLE | Apple Pay/FairPlay/attestation définitivement exclus |
| Extinction | RESEARCH | `PSCI SYSTEM_OFF` peut ressortir en reset sur TF-A MT8189 (à mesurer) |
| RAM 4/8 Go | INCONNU | À mesurer (`/memory` runtime) |

Voir aussi `docs/TROUBLESHOOTING.md`.
