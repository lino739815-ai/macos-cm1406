# Firmware — origine et licences

| Fichier | Origine | Licence | Dans le dépôt ? |
|---|---|---|---|
| `mediatek/mt7925/WIFI_RAM_CODE_MT7925_1_1.bin` | linux-firmware (MediaTek) | LICENCE.mediatek (redistribuable) | oui |
| `mediatek/mt7925/WIFI_MT7925_PATCH_MCU_1_1_hdr.bin` | linux-firmware | idem | oui |
| `mediatek/mt7925/BT_RAM_CODE_MT7925_1_1_hdr.bin` | linux-firmware | idem | oui |
| `mediatek/mt8189/scp.img` | recovery ChromeOS TARKIN (appareil) | MediaTek/non redistribuable | **non** (externe) |
| kernelcache VMAPPLE + trustcache | IPSW Apple (utilisateur) | Apple (aucune redistribution) | **non** (externe) |

SHA-256 épinglés : `MANIFEST.sha256` (redistribuables) et
`EXPECTED_EXTERNAL.sha256` (à remplir par l'utilisateur).
Même politique que le projet de référence : aucun binaire Apple, aucun
firmware constructeur non redistribuable dans Git.
