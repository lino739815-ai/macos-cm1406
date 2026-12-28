# HARDWARE — plateforme TARKIN (ASUS Chromebook CM14 CM1406)

> **Statut** : `RESEARCH`. Document de référence matérielle.
> Règle : **chaque ligne est soit sourcée, soit marquée `INCONNU`.** Aucune déduction n'est
> présentée comme un fait.

## 1. Identité de la machine

| Élément | Valeur | Source / statut |
|---|---|---|
| Modèle | ASUS Chromebook CM14, `CM1406` (variante CM1406CM4A) | fiche produit / `[DÉMONTRÉ]` référence fabricant |
| Carte (DT) | `google,tarkin` | rapport utilisateur + `[DÉMONTRÉ]` coreboot 25.09 (« Google Tarkin ») |
| Famille de baseboard | `Skywalker` | presse spécialisée ChromeOS `[DÉMONTRÉ]` |
| SoC | MediaTek **MT8189** = **Kompanio 540** | annonce MediaTek (oct. 2025) `[DÉMONTRÉ]` |
| Architecture | ARM64 / AArch64, **ARMv8.2-A** | `[DÉMONTRÉ]` fiche SoC |
| Firmware | coreboot → TF-A BL31 (EL3) → depthcharge, vboot2 | `[DÉMONTRÉ]` doc TF-A plateforme `mt8189` |
| **Pas d'UEFI** | aucun firmware UEFI public pour Chromebook ARM | `[DÉMONTRÉ]` par absence |

⚠️ **Révisions** : un nom de carte ne suffit pas à identifier une révision. `board_id`, `sku_id`,
et la version du firmware doivent être relevés sur la machine (voir §5).

## 2. Matrice de compatibilité macOS

<!-- BEGIN GENERATED: hardware-matrix -->
| Composant | Matériel | Contrôleur | Pilote Linux | Pilote macOS | État | Confiance |
|---|---|---|---|---|---|---|
| **CPU** | 2x Cortex-A78 @2,6 GHz + 6x Cortex-A55 @2,0 GHz, ARMv8.2-A | cluster ARMv8.2 + PSCI (TF-A BL31) | arch/arm64 (générique) | aucun (XNU attend une plateforme Apple) | `RESEARCH` | DÉMONTRÉ |
| **Contrôleur d'interruptions** | GICv3 MediaTek + sysirq (à confirmer sur le DT Tarkin) | arm,gic-v3 (+ mediatek,sysirq) | drivers/irqchip/irq-gic-v3.c, irq-mtk-sysirq.c | aucun ; l'arbre XNU ouvert ne fournit qu'un pilote AIC | `RESEARCH` | THÉORIQUE |
| **GPU** | ARM Mali-G57 MC2 (~243 GFLOPS FP32) | Valhall (Mali-G57) | drivers/gpu/drm/panfrost (reverse engineering) | aucun : aucun backend Metal pour Mali n'existe publiquement | `BLOCKED` | DÉMONTRÉ |
| **RAM** | LPDDR5X 4 ou 8 Go (déclaré par le demandeur) ; LPDDR5-6400/LPDDR4X-4266 selon la fiche SoC | contrôleur mémoire MediaTek + noyau DVFS/EMI | drivers/memory, devfreq (ChromeOS) | aucun (XNU gère la mémoire, pas le contrôleur) | `RESEARCH` | INCONNU |
| **Stockage interne (eMMC)** | eMMC 5.1, 64/128/256 Go (mmcblk0) | MediaTek MSDC (à confirmer) | drivers/mmc/host/mtk-sd.c | aucun : macOS n'a pas de pilote eMMC/SD hôte générique | `RESEARCH` | INCONNU |
| **Stockage amovible (USB)** | 2x USB-C + 1x USB-A (contrôleurs intégrés au SoC) | xHCI MediaTek (à confirmer) + DWC3 pour le mode dual-role | drivers/usb/host/xhci*, dwc3 | AppleUSBXHCIPCI via pont (approche Pectin), non porté | `RESEARCH` | THÉORIQUE |
| **Wi-Fi / Bluetooth** | MediaTek MT7925 (Wi-Fi 7, Bluetooth) | MT7925 (PCIe ou SDIO selon câblage, à confirmer) | drivers/net/wireless/mediatek/mt76/mt7925 | aucun ; AnxWiFi80211 (Anathema) couvre MT7921/MT7922, pas MT7925 | `BLOCKED` | DÉMONTRÉ |
| **Écran interne** | 14" 1920x1200 WUXGA, eDP (ou MIPI-DSI 4 voies) | MediaTek display (OVL/RDMA/DSI/eDP) | drivers/gpu/drm/mediatek (mtk_drm, mtk_dsi, mtk_dp) | aucun | `RESEARCH` | THÉORIQUE |
| **Sortie HDMI** | HDMI 1.4b (déclaré par le demandeur) | MediaTek HDMI TX (à confirmer) | mtk_dp / mtk_hdmi (ChromeOS) | aucun | `RESEARCH` | INCONNU |
| **Audio** | codec intégré — référence exacte à identifier (candidat non vérifié : RT5650) | I2S/audio DSP MediaTek | mt8189_rt5650 (arbre ChromeOS, non vérifié) | aucun | `NOT STARTED` | INCONNU |
| **Clavier** | clavier interne du Chromebook | Google EC (transport SPI/eSPI à confirmer) + matrice | drivers/platform/chrome/cros_ec*, cros_ec_keyb | aucun (AnathemaEC est un EC ACPI x86, protocole différent) | `NOT STARTED` | THÉORIQUE |
| **Pavé tactile** | pavé I2C (à confirmer) | I2C-HID (fabricant à identifier) | i2c-hid + hid-multitouch | aucun ; AnathemaI2CHID (x86/QEMU) est une inspiration | `NOT STARTED` | INCONNU |
| **Keystore / identité** | aucun Secure Enclave | — | — | substituts logiciels (IOAESAccelerator + NVStore) comme Pectin | `RESEARCH` | THÉORIQUE |
| **Fonctions Secure Enclave (Apple Pay, FairPlay, attestation)** | absent | — | — | impossible | `NOT POSSIBLE` | DÉMONTRÉ |
| **Chaîne de démarrage** | coreboot + TF-A BL31 + depthcharge | vboot2 / FIT | depthcharge charge un noyau Linux en FIT | aucun : payload à écrire (stage0) ; pas d'UEFI | `RESEARCH` | DÉMONTRÉ |
| **Énergie / thermique** | PMIC MediaTek + LVTS + DVFS | SCPSYS / LVTS | drivers/soc/mediatek, thermal, cpufreq | aucun | `NOT STARTED` | INCONNU |

> Table générée depuis `hardware/compatibility.json` par `scripts/gen_matrix.py`. Ne pas éditer à la main : modifier le JSON puis régénérer.
<!-- END GENERATED: hardware-matrix -->

## 3. Données déclarées par le demandeur, à vérifier

Ces valeurs viennent de la fiche du modèle fournie par l'utilisateur, **pas** d'une source primaire
consultée. Elles sont donc `INCONNU` jusqu'à mesure.

| Donnée déclarée | Ce que disent les sources | Écart / action |
|---|---|---|
| Mémoire **LPDDR5X** | la fiche SoC annonce LPDDR5-6400 / LPDDR4X-4266 | vérifier le nœud `/memory` et `dmidecode`-équivalent (`/sys/firmware/memmap`) |
| 4 Go ou 8 Go | idem | mesurer la taille réelle |
| eMMC 64/128/256 Go | eMMC 5.1 supporté par le SoC | `lsblk`, `mmc extcsd read` sous ChromeOS |
| Écran 1920×1200 WUXGA | eDP 1.4b / DSI 4 voies, jusqu'à 1600p | lire le timing du panneau dans le DT |
| **HDMI 1.4b** | MediaTek indique **4K60 externe non supporté** sur Kompanio 540 | mesurer la résolution max réellement obtenue en ChromeOS |
| Wi-Fi 6E/7 **MT7925** | MT7925 = Wi-Fi 7 chez MediaTek | confirmer le bus (PCIe ou SDIO) via `lspci`/DT |
| Audio « codec intégré » | candidat `mt8189_rt5650` cité par des rapports communautaires | **non vérifié** : lire `/proc/asound/cards` |

## 4. Ce que documente l'arbre ChromeOS (GPL-2.0) — source registre

Sans TRM public, la seule documentation registre est le noyau ChromeOS. Les fichiers à citer
(jamais à copier dans ce dépôt MIT) :

| Bloc | Fichier de référence | Usage pour ce projet |
|---|---|---|
| eMMC | `drivers/mmc/host/mtk-sd.c` | séquences du contrôleur MSDC |
| Display | `drivers/gpu/drm/mediatek/*` (`mtk_drm`, `mtk_dsi`, `mtk_dp`) | OVL/RDMA, timings eDP |
| Pinctrl | `drivers/pinctrl/mediatek/pinctrl-mt8189.c` | mux des broches (I²C, EC, DSI) |
| Horloges | `drivers/clk/mediatek/clk-mt8189.c` | arbre d'horloges (très volumineux) |
| IRQ | `drivers/irqchip/irq-mtk-sysirq.c` | routage des interruptions externes |
| EC | `drivers/platform/chrome/cros_ec*` | protocole clavier/EC |
| Pavé | `drivers/hid/i2c-hid`, `hid-multitouch` | hypothèse I²C-HID |
| Wi-Fi | `drivers/net/wireless/mediatek/mt76/mt7925` | firmware + séquences radio |
| Audio | `sound/soc/mediatek/mt8189*` | codec/I²S (à confirmer) |
| DT | `arch/arm64/boot/dts/mediatek/mt8189-skywalker-tarkin.dts` | **source de vérité** du câblage |

## 5. Analysable **sans** la machine

Le DTB de Tarkin n'est pas dans le firmware : il voyage avec le noyau, donc dans l'image
ChromeOS. On peut donc répondre à la moitié des questions depuis un PC :

```sh
python3 tools/device-tree/extract_dtb.py <image ChromeOS> --out dtb/
python3 tools/device-tree/dts_scan.py dtb/dtb-XXXXXXXX.dtb
```

Cela donne : génération du GIC, nœuds `mmc`, `usb`, `i2c`, `wifi`, panneau, `ramoops`,
`chosen`. **Aucune interaction avec le Chromebook.**

## 5 bis. À mesurer sur la machine (lecture seule)

Script fourni : `tools/hardware-info/collect.sh` (n'écrit rien sur la machine, masque les
identifiants). Liste minimale :

```sh
crossystem                      # board_id, sku_id, devsw_boot, mainfw_type, wp_status, fwid
cat /proc/cpuinfo               # MIDR, features Linux (indice, pas preuve)
cat /proc/device-tree/model ; ls /proc/device-tree
cat /sys/firmware/devicetree/base/interrupt-controller*/compatible
lsblk -o NAME,SIZE,ROTA,TRAN,MODEL
dmesg | grep -Ei 'gic|msdc|edp|dsi|mt7925|cros_ec|thermal|pcie'
cat /proc/asound/cards ; cat /proc/bus/input/devices
ectool version                  # si disponible
```

Puis, par **payload** (stage0, `boot/architecture/stage0/`) :

| Registre / information | Pourquoi |
|---|---|
| `CurrentEL` | décide de l'existence du shim EL2 (verrou V1) |
| `MIDR_EL1` | identification exacte des cœurs et révision |
| `ID_AA64ISAR0_EL1` / `ID_AA64ISAR1_EL1` | PAC, atomics, crypto, FlagM |
| `ID_AA64PFR0_EL1` / `ID_AA64PFR1_EL1` | EL0/EL1 64 bits, SVE, MTE, RAS |
| `ID_AA64MMFR0_EL1` | granules de page supportés (4K/16K/64K) — **critique** |
| `/memory` du DT | carte mémoire réelle |
| version GIC (compatible DT) | verrou V2 |

## 6. Ce qui n'existe pas et n'existera pas

* **Secure Enclave** : ces fonctions sont `NOT POSSIBLE` (voir matrice).
* **TRM MediaTek public** : la documentation restera indirecte.
* **Firmware UEFI** : aucun pour cette plateforme.

## 7. Sources

* Trusted Firmware-A, plateforme MT8189 — <https://tf-a.docs.trustedfirmware.org/en/lts-v2.14.9/plat/mt8189.html>
* coreboot 25.09 (ajout `Google Tarkin`) — <https://www.phoronix.com/news/Coreboot-25.09-Released>
* Fiche SoC MT8189 / Kompanio 540 — <https://www.notebookcheck.net/MediaTek-Kompanio-540-MT8189-Processor-Benchmarks-and-Specs.1451380.0.html>
* Quirks GICv3 des Chromebooks MediaTek (`mediatek,gicr-save-quirk`) — fil `irqchip/gic-v3` sur lore.kernel.org
* Exemple GICv3 MediaTek + `sysirq` — `arch/arm64/boot/dts/mediatek/mt8183.dtsi`
* Pectin (pratique de portage ARM) — <https://github.com/Cosmo/pectin>
