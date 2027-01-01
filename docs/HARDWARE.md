# HARDWARE — ASUS Chromebook CM14 CM1406 (carte `google,tarkin`, SoC MT8189)

> **Statut** : `DEVELOPMENT` pour l'inventaire (données [DÉMONTRÉES] par les DTS amont),
> `RESEARCH` pour les registres internes des blocs (pas de TRM public).
>
> **Sources primaires** (GPL-2.0 OR MIT, © 2025 Google Inc., miroir
> `sevki/bazel-linux` kernel@`cdc0382add`) :
> `mt8189.dtsi`, `mt8189-skywalker.dtsi`, `mt8189-skywalker-tarkin.dts` et les
> overlays CM1406 (`-kb-cm1406`, `-ca-kb-cm1406`, `-touchscreen`, `-kb-cm1406-backlight`).
> Inventaire machine : `docs/HARDWARE_MATRIX.md` (généré depuis
> `hardware/compatibility.json`). Carte des registres codée :
> `macos/cm1406/include/cm1406_regs.h`.

## 1. Identité

| Élément | Valeur | Source |
|---|---|---|
| Modèle | ASUS Chromebook CM14 `CM1406` (variante CM1406CM4A) | fiche produit |
| Carte | `google,tarkin` (« Google Tarkin board ») | tarkin.dts `model/compatible` |
| Baseboard | `Skywalker` (famille MT8189/Kompanio 540) | skywalker.dtsi |
| SoC | MediaTek **MT8189** (Kompanio 540), ARMv8.2-A | mt8189.dtsi |
| Firmware | coreboot → TF-A BL31 (EL3) → depthcharge, vboot2/FIT — **pas d'UEFI** | doc TF-A `mt8189` |
| DRAM | base physique `0x40000000` (`memory@40000000`), taille remplie par le bootloader | mt8189.dtsi |

⚠️ Un nom de carte ne suffit pas : `board_id`/`sku_id` et la version du firmware
doivent être relevés sur la machine (`tools/hardware-info/collect.sh`).

## 2. CPU et clusters

- `cpu0..cpu5` : Cortex-**A55** @ 2,0 GHz (`clock-frequency = 2000000000`, capacité 358), cluster0.
- `cpu6..cpu7` : Cortex-**A78** (`reg 0x600/0x700`, capacité 1024), cluster1.
  Le DTS déclare `clock-frequency = 3000000000` pour les A78 (la fiche marketing
  annonce 2,6 GHz : le DTS fait foi pour l'enregistrement, la fréquence réelle
  se mesure).
- `enable-method = "psci"`, `psci { compatible = "arm,psci-1.0"; method = "smc"; }`
  → TF-A BL31 en EL3 sert `CPU_ON/SUSPEND/SYSTEM_RESET` par SMC.
- États d'idle PSCI : `cpu-off-l/b` + `cpu_s2idle` (suspend-to-idle système).

## 3. Interrupts et timer

- **GICv3** (`gic: interrupt-controller@c000000`, `arm,gic-v3`) :
  distributor `0x0C000000` (0x40000), redistributor `0x0C400000` (0x200000),
  PPI maintenance 9, partitions PPI : cluster0 = cpu0-5, cluster1 = cpu6-7.
- **Timer** (`arm,armv8-timer`) : PPI 13 (secure), 14 (physique), 11 (virtuel), 10 (hyp).
  La fréquence (`CNTFRQ_EL0`) n'est **pas** dans le DTS : elle est lue au boot,
  jamais codée en dur (`CM1406Platform`).
- Routage GPIO→SPI : `mediatek,sysirq` (interrupt-controller secondaire pinctrl).

## 4. Stockage

| Contrôleur | Registre | IRQ | Bus/DTS | État Tarkin |
|---|---|---|---|---|
| eMMC (mmc0, MSDC) | `0x11230000`/0x10000, phy `0x11E70000` | SPI 387 | bus-width 8, HS200 200 MHz, `vmmc=mt6359_vemc_1`, `vqmmc=mt6359_vufs` | **okay** |
| SD (mmc1) | `0x11240000` | SPI 388 | bus-width 4 | **disabled** |
| UFS (ufshci) | `0x112B0000`/0x2300 | SPI 393 | — | **disabled** (pas de puce UFS sur ce SKU) |
| SPI NOR (BIOS) | `0x11018000` | — | jedec,spi-nor | ⚠️ **ne jamais toucher** |

## 5. USB (5 contrôleurs xHCI MediaTek)

`mediatek,mt8189-xhci` + `mediatek,mtk-xhci`, reg-names `"mac","ippc"`
(`ippc` = mac+0x3E00), IRQ hôte SPI + wakeup GPIO :

| Contrôleur | MAC | SPI | Rôle Tarkin |
|---|---|---|---|
| xhci0 SSUSB0 | `0x11200000` | 385 | u3port0 **désactivé** par Skywalker (USB2 seul ici) |
| xhci1 SSUSB1 | `0x11210000` | 386 | `vbus=pp3300_s3` |
| xhci2 SSUSB2 | `0x11220000` | 472 | caméra (`pp3300_ucam_x`) |
| xhci3 SSUSB3 | `0x11260000` (taille **0x2E00**) | 473 | hub interne `usbbda,411`/`5411` |
| xhci4 SSUSB4 | `0x11270000` | 474 | Bluetooth interne (`bt_pins`, GPIO145 BT_KILL) |

Connecteurs (via hub SSUSB3, endpoints Tarkin) : dsp1→**USB-C1 (right)**,
dsp2→**USB-A0**, dsp3→**USB-C0 (left)**, dsp4→WWAN (absent sur CM1406).
USB-C0/C1 sont exposés par l'EC en UCSI (`usb-c-connector`, rôles dual/source).

## 6. PCIe et Wi-Fi/BT MT7925

- Hôte PCIe `pcie@112F0000` (`mediatek,mt8189-pcie` + `mt8192-pcie`), SPI 467,
  fenêtre MMIO `0x30000000` + `0x04000000`, pins GPIO48 (WAKE), 49 (PERST),
  50 (CLKREQ) — `&pcie status = "okay"` (Skywalker).
- **MT7925** (Wi-Fi 7 sur PCIe, Bluetooth sur xHCI4) : `14c3:7925`.
  GPIO146 `WIFI_KILL_1V8_L`, GPIO145 `BT_KILL_1V8_L`.
- Firmwares redistribuables linux-firmware fournis : `firmware/redistributable/mediatek/mt7925/`
  (même puce que le projet de référence N1X).

## 7. GPU

**Mali-G57 Valhall JM** (`gpu@13000000`/0x4000, `arm,mali-valhall-jm` +
`mediatek,mt8189-mali`), IRQ job/mmu/gpu = SPI 271/270/269, alimenté par
`mt6359_vproc1`/`vsram_proc1`, domaines SCPSYS MFG2/MFG3.
**Aucun pilote Metal pour Mali n'existe** → statut `BLOCKED` (voir `docs/GRAPHICS.md`).

## 8. Affichage

- **Interne eDP** : `edp-tx@11B70000` (SPI 380), 4 voies, lien max 5,4 Gbps/voie
  (HBR2), panneau `edp-panel` sur l'`aux-bus`, alimenté `pp3300_edp_x`
  (GPIO25 `EN_PP3300_EDP_X`), HPD GPIO28. **Les timings du panneau ne sont pas
  dans le DTS** (panneau générique) : ils se lisent par EDID sur le canal AUX.
  La fiche annonce 1920×1200 — `[INCONNU]` tant que l'EDID n'a pas été lu.
- **Rétroéclairage** : `pwm-backlight` sur `disp_pwm0@1100E000` (SPI 471),
  période 500000 ns (2 kHz), niveaux 0..1023, défaut 576, enable GPIO13.
- **HDMI externe** : `DSI0@14016000` (SPI 326, 4 voies) → bridge ITE IT61620
  (I2C6 @0x58, IRQ GPIO128, reset GPIO127) → `hdmi-connector`.
- **USB-C DP** : `dp-tx@11B60000` (SPI 199).
- La fiche SoC indique **4K60 externe non supporté** sur Kompanio 540 : plafond à mesurer.

## 9. Audio

- AFE `mt8189-afe-pcm@11050000` (SPI 392), DMA réservé `0x60000000`/0x2900000.
- Codec **Realtek RT5650** sur `ap_i2c_aud` (I2C2) @0x1A — ⚠️ c'est le DTS
  **Tarkin** qui l'impose (les autres Skywalker utilisent un NAudio8825).
  Jack-detect GPIO4 (`HP_INT_ODL`, montant des deux fronts sur Tarkin),
  `CODEC_PWR_SOC_EN` GPIO30, DMIC0 (GPIO119/120).
- Machine son : `mediatek,mt8189-rt5650-sound`, liens `I2SOUT0_BE`/`I2SIN0_BE`.

## 10. Entrées et EC — les variantes comptent

Le **cros_ec** (EC principal) est sur **SPI0** (`0x11010800`, SPI 459),
`google,cros-ec-spi`, 3 MHz, IRQ GPIO132 (`EC_AP_INT_ODL`, niveau bas).
L'EC fingerprint est séparé, sur SPI1 (`google,cros-ec-fp`, GPIO129/134/133).

- **Clavier** : piloté par l'EC (matrice MKBP). Overlay **CM1406 : 18 colonnes**,
  rangée supérieure physique T1..T13 + touche 76 :
  BACK, REFRESH, ZOOM, SCALE, SYSRQ, BRT−, BRT+, DICTATE/MUTE… selon variante.
  ⚠️ Deux overlays existent : **US** (`…-kb-cm1406.dtso`, T8=DICTATE,
  T9=ACCESSIBILITY) et **CA-FR** (`…-ca-kb-cm1406.dtso`, + `0x03,0x0E KEY_102ND`
  pour la touche Contrôle droit). Le pilote doit détecter la variante.
- **Pavé tactile** (I2C7 `0x11F30000`, SPI 211, IRQ GPIO125) : la base Skywalker
  déclare `hid-over-i2c@0x15` ; le DTS Tarkin ajoute deux candidats
  `fail-needs-probe` : PixArt @0x15 et **Elan EKTH3000 @0x2C**
  (`elan,ekth3000`). Le pilote sonde les deux adresses.
- **Tactile** (I2C4 `0x11D71000`, SPI 208, IRQ GPIO15, reset GPIO126) :
  l'overlay Tarkin remplace l'ILI2901 de base par **Elan EKTH3500 @0x10** ou
  **Parade TC3408 @0x24** selon le SKU soudé.
- **Batterie** : SBS (`sbs-battery@0x0F`) derrière le tunnel I2C de l'EC
  (`google,remote-bus = <4>`, retours : retry I2C 2, poll 10).
- **TPM** : Ti50 (`google,ti50`/`cr50`) sur I2C3 @0x50, IRQ GPIO138 — sert à la
  chaîne ChromeOS vérifiée, **pas** à macOS (documenté pour éviter la confusion
  avec un Secure Enclave, qui n'existe pas ici).

## 11. Buses I2C (mediatek,mt8188-i2c @400 kHz côté AP)

| Bus | Base | SPI | Usage Tarkin |
|---|---|---|---|
| i2c0 | 0x11C20000 | 274 | capteurs SCP (`scp_i2c_sensor`) |
| i2c1 | 0x11C21000 | 275 | (omis) |
| **i2c2 `ap_i2c_aud`** | 0x11B20000 | 276 | **RT5650 @0x1A** |
| i2c3 `ap_i2c_tpm` | 0x11D70000 | 277 | Ti50 @0x50 |
| **i2c4 `ap_i2c_tchscr`** | 0x11D71000 | 208 | **tactile** (overlay) |
| i2c5 `ap_i2c_sar` | 0x11D72000 | 209 | SAR SX9324 @0x28 — désactivé sur Tarkin |
| i2c6 `ap_i2c_hdmi` | 0x11D73000 | 210 | **IT61620 @0x58** |
| **i2c7 `ap_i2c_tchpad`** | 0x11F30000 | 211 | **pavé tactile** |
| i2c8 | 0x11F31000 | 212 | (omis) |

## 12. Divers SoC (références pour les pilotes)

- Pinctrl `0x10005000` (+ banques 0x11B50000…), horloges `topckgen 0x10000000`,
  infra-ao `0x10001000`, apmixedsys `0x1000C000`, SCPSYS `0x1C001000`,
  watchdog `0x1C00A000`, IOMMU infra `0x10330000`/`0x1033A000`,
  LVTS thermique `0x10315000` (SPI 218/219), DVFS hybride `cpuhvfs@100A00`.
- PMIC MT6359 (SPMI, IRQ GPIO194), RTC `mt6359rtc`, SCP
  (`mediatek/mt8189/scp.img`, région réservée `0x50000000`/0x2900000 côté Skywalker).
- SMI/LARB : nombreux contrôleurs IOMMU par sous-système (affichage, codec…) —
  granularité DMA 4 Kio du SMI vs pages 16 Kio de XNU = verrou V3
  (`docs/FEASIBILITY.md`).

## 13. Données déclarées, à vérifier sur la machine

| Donnée déclarée | État |
|---|---|
| RAM LPDDR5X 4/8 Go | `[INCONNU]` — lire `/memory` du DTB runtime / `MemTotal` |
| eMMC 64/128/256 Go | `[INCONNU]` — EXT_CSD |
| Écran 1920×1200 | `[INCONNU]` — EDID du panneau (absent du DTS) |
| HDMI 1.4b | pont IT61620 confirmé DTS ; plafond réel `[INCONNU]` |
| MT7925 Wi-Fi 7 | `[DÉMONTRÉ]` PCIe + pins DTS |
| Codec RT5650 | `[DÉMONTRÉ]` DTS Tarkin (`realtek,rt5650`) |

## 14. Ce que le noyau ChromeOS documente (citations, jamais de copie GPL)

| Bloc | Fichier de référence |
|---|---|
| eMMC MSDC | `drivers/mmc/host/mtk-sd.c` |
| I2C | `drivers/i2c/busses/i2c-mt65xx.c` |
| SPI | `drivers/spi/spi-mt65xx.c` |
| PCIe gen3 | `drivers/pci/controller/pcie-mediatek-gen3.c` |
| Affichage/eDP | `drivers/gpu/drm/mediatek/mtk_dp.c`, `mtk_dsi.c`, `mtk_drm_ddp_comp.c` |
| HDMI bridge | `drivers/gpu/drm/bridge/ite-it61620.c` |
| Audio | `sound/soc/codecs/rt5650.c`, `sound/soc/mediatek/mt8189*` |
| EC | `drivers/platform/chrome/cros_ec*`, `include/linux/platform_data/cros_ec_commands.h` |
| Wi-Fi | `drivers/net/wireless/mediatek/mt76/mt7925` |
| GPU | `drivers/gpu/drm/panthor` (reverse engineering Valhall) |
