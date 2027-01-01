# HARDWARE_MATRIX — CM1406 / google,tarkin (généré, ne pas éditer à la main)

Modèle : ASUS Chromebook CM14 (CM1406) — SoC : MediaTek MT8189 (Kompanio 540) — carte : `google,tarkin`

> Source des données : `hardware/compatibility.json`, alimenté par les DTS amont
> (voir `docs/HARDWARE.md`). Régénérez : `python3 scripts/gen_matrix.py`.

| Composant | Matériel | Registre | IRQ | Pilote macOS | État | Confiance |
|---|---|---|---|---|---|---|
| **CPU** | 6x Cortex-A55 @2.0 GHz (cpu0-5) + 2x Cortex-A78 (cpu6-7), ARMv8.2-A, PSCI-1.0 SMC | `enable-method=psci` |  | macos/cm1406/xnu (shim EL1) + CM1406Platform | `DEVELOPMENT` | DÉMONTRÉ |
| **Contrôleur d'interruptions** | ARM GICv3 (arm,gic-v3) | `dist 0x0C000000/0x40000, redist 0x0C400000/0x200000` | PPI 9 maintenance ; partitions PPI cluster0=cpu0-5, cluster1=cpu6-7 | CM1406Platform (gicv3) | `DEVELOPMENT` | DÉMONTRÉ |
| **Timer système** | ARM generic timer (arm,armv8-timer) | `CNTFRQ lu au boot par stage0` | PPI 13/14/11/10 (phys secure/phys/virt/hyp) | CM1406Platform (mach_timebase) | `DEVELOPMENT` | DÉMONTRÉ |
| **UART debug** | MediaTek 16550-compatible, uart0 | `0x11001000/0x1000` | SPI 397 | stage0 (console série) ; aucun en macOS | `DEVELOPMENT` | DÉMONTRÉ |
| **Pinctrl / horloges / SCPSYS** | mediatek,mt8189-pinctrl + topckgen/infra-ao/apmixedsys + scpsys | `pinctrl 0x10005000, topckgen 0x10000000, scpsys 0x1C001000` | - | CM1406Platform (power/clock helpers) | `DEVELOPMENT` | DÉMONTRÉ |
| **Stockage interne eMMC** | MSDC eMMC 5.1, bus-width 8, HS200 200 MHz (mmc0) | `0x11230000/0x10000, phy 0x11E70000` | SPI 387 | CM1406eMMC (IOBlockStorageDevice) | `DEVELOPMENT` | DÉMONTRÉ |
| **SD amovible** | MSDC SD (mmc1), bus-width 4 | `0x11240000/0x1000` | SPI 388 | CM1406eMMC (instance 1, désactivée par défaut) | `NOT STARTED` | DÉMONTRÉ |
| **UFS** | UFHCI (mediatek,mt8183-ufshci) | `0x112B0000/0x2300` | SPI 393 | aucun | `NOT STARTED` | DÉMONTRÉ |
| **USB xHCI x5** | 5x xHCI MediaTek (SSUSB0..4) + hub interne usbbda,411/5411 sur SSUSB3 | `0x11200000, 0x11210000, 0x11220000, 0x11260000 (0x2e00), 0x11270000` | SPI 385/386/472/473/474 (+ wakeup GPIO) | CM1406USB (pont MMIO -> AppleUSBXHCIPCI, patron Pectin) | `DEVELOPMENT` | DÉMONTRÉ |
| **PCIe + Wi-Fi/BT MT7925** | Hôte PCIe MediaTek (fenêtre MMIO 0x30000000/0x4000000) -> MT7925 Wi-Fi 7 ; BT sur xHCI4 | `pcie-mac 0x112F0000/0x4000` | SPI 467 (hôte) ; GPIO48 WAKE, 49 PERST, 50 CLKREQ, 146 WIFI_KILL, 145 BT_KILL | CM1406PCIe + CM1406WiFi (userspace, patron N1X mt7925) | `DEVELOPMENT` | DÉMONTRÉ |
| **GPU Mali-G57** | ARM Mali-G57 (Valhall JM), alimenté mt6359_vproc1/vsram_proc1 | `0x13000000/0x4000` | SPI 271 job, 270 mmu, 269 gpu | CM1406GPU : sonde lecture seule uniquement | `BLOCKED` | DÉMONTRÉ |
| **Écran interne eDP** | Panneau eDP (edp-panel) via edp-tx, 4 voies, lien max 5.4 Gbps/lane (HBR2), pp3300_edp_x via GPIO25, HPD GPIO28 | `edp-tx 0x11B70000/0x14000, phy 0x11E10000` | SPI 380 | CM1406Display (IOMobileFramebufferLegacy linéaire, sans Metal) | `DEVELOPMENT` | DÉMONTRÉ |
| **Rétroéclairage** | pwm-backlight sur disp_pwm0, GPIO13 EDP_BL_EN, niveaux 0..1023 (défaut 576) | `disp_pwm0 0x1100E000/0x1000` | SPI 471 | CM1406Display (setDisplayBrightness) | `DEVELOPMENT` | DÉMONTRÉ |
| **Sortie HDMI** | DSI0 (4 voies) -> bridge ITE IT61620 (I2C) -> HDMI ; DP-TX pour USB-C | `dsi0 0x14016000, dp-tx 0x11B60000` | SPI 326 (DSI), 199 (DP), GPIO128 INT / GPIO127 RST (bridge) | CM1406HDMI (sonde bridge) + CM1406DSI (sonde DSI0) | `DEVELOPMENT` | DÉMONTRÉ |
| **Panneau eDP (alimentation)** | edp-panel générique via edp-tx ; régulateur pp3300_edp_x 3,3 V (off-on-delay 500 ms), backlight enable GPIO13, HPD GPIO28 | `GPIO25 (EN_PP3300_EDP_X), GPIO13 (EDP_BL_EN_1V8), GPIO28 (HPD)` | — | CM1406Panel : séquence documentée, non exécutée (pas de pilote GPIO) | `DEVELOPMENT` | DÉMONTRÉ |
| **Pipeline MDP/OVL (compositeur)** | MMSYS : mutex, disp_ovl0_4l/disp_ovl1_4l, disp_rdma0/rdma1, color/ccorr/aal/gamma/dither, GCE/CMDQ | `mmsys 0x14000000, mutex 0x14001000, ovl0 0x14002000, ovl1 0x14003000, rdma0 0x14006000, rdma1 0x14007000` | SPI 302/304 (OVL), 308/309 (RDMA), 332 (mutex) | CM1406MDP : sonde ovl0/rdma0/mutex lecture seule | `DEVELOPMENT` | DÉMONTRÉ |
| **Contrôleur DSI0 (sortie HDMI)** | DSI0 MT8189, PHY mipi_tx_config0, 4 voies DSI vers IT61620 | `0x14016000/0x1000` | SPI 326 | CM1406DSI : sonde lecture seule (CON_CTRL/MODE_CTRL [THÉORIQUE]) | `DEVELOPMENT` | DÉMONTRÉ |
| **DP-TX USB-C** | Émetteur DisplayPort MT8189 (DP Alt-Mode USB-C), domaine MT8189_POWER_DOMAIN_DP_TX, PHY 0x11C10000 | `0x11B60000/0x5000 (+ phy 0x11C10000/0x1500)` | SPI 199 | CM1406DP : sonde lecture seule (reg0/reg1 [THÉORIQUE]) | `DEVELOPMENT` | DÉMONTRÉ |
| **Audio** | AFE MT8189 + codec Realtek RT5650 (I2C2 @0x1A, jack GPIO4, CODEC_PWR GPIO30, DMIC0) ; liens I2SOUT0/I2SIN0 | `afe 0x11050000/0x10000, DMA réservé 0x60000000/0x2900000` | SPI 392 (AFE) | CM1406Audio (IOAudioDevice) | `DEVELOPMENT` | DÉMONTRÉ |
| **Clavier (via EC)** | Clavier matriciel piloté par cros_ec (SPI0), overlay CM1406 : 18 colonnes, rangee Fn T1..T13 ; variantes US et CA-FR différentes | `spi0 0x11010800 ; EC en GPIO132 LEVEL_LOW, 3 MHz` | SPI 459 (SPI0) + GPIO132 | CM1406EC (IOHIDKeyboard via cros_ec MKBP) | `DEVELOPMENT` | DÉMONTRÉ |
| **Pavé tactile** | I2C7 : base hid-over-i2c@0x15 ; Tarkin ajoute elan,ekth3000@0x2C (et un pixart@0x15 fail-needs-probe), IRQ GPIO125 | `i2c7 0x11F30000` | SPI 211 + GPIO125 LEVEL_LOW | CM1406Touchpad (I2C+HID PTP, patron N1XI2CHID/N1X) | `DEVELOPMENT` | DÉMONTRÉ |
| **Écran tactile** | I2C4 : overlay Tarkin elan,ekth3500@0x10 ou parade,tc3408@0x24 (IRQ GPIO15, RST GPIO126) ; base ili2901@0x41 retirée par Tarkin | `i2c4 0x11D71000` | SPI 208 + GPIO15 LEVEL_LOW | CM1406Touchscreen | `DEVELOPMENT` | DÉMONTRÉ |
| **Batterie / EC** | Batterie SBS (sbs,sbs-battery) derrière le tunnel I2C cros_ec, remote-bus 4 ; EC aussi : UCSI USB-C, LED clavier | `tunnel EC (SPI0)` | GPIO132 | CM1406Battery (AppleSmartBattery) | `DEVELOPMENT` | DÉMONTRÉ |
| **TPM Ti50 / fingerprint** | TPM Google Ti50 (I2C3 @0x50, GPIO138) ; EC fingerprint séparé sur SPI1 (GPIO129/134/133) | `i2c3 0x11D70000 ; spi1 0x11011800` | SPI 277 / SPI 460 | aucun (hors périmètre macOS) | `NOT STARTED` | DÉMONTRÉ |
| **Secure Enclave** | absent (pas d'équivalent SEP ; Ti50 != SEP) | `-` | - | substituts logiciels (patron Pectin : IOAESAccelerator + keystore GPT dédié) | `NOT POSSIBLE` | DÉMONTRÉ |
| **Chaîne de démarrage** | coreboot -> TF-A BL31 (EL3) -> depthcharge (vboot2/FIT) ; PAS d'UEFI | `-` | - | boot/stage0 (payload depthcharge Image arm64 -> EL1 XNU) | `DEVELOPMENT` | DÉMONTRÉ |
| **Énergie / thermique** | PMIC MT6359 (SPMI, IRQ GPIO194), LVTS (onglets 0x10315000 SPI 218/219), DVFS hybride cpufreq-hybrid | `0x10315000 ; cpuhvfs@100a00` | SPI 218/219 ; GPIO194 PMIC | CM1406Platform (capteurs LVTS, états PSCI) | `RESEARCH` | DÉMONTRÉ |
