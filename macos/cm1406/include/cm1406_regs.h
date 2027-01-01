/* SPDX-License-Identifier: MIT */
/*
 * cm1406_regs.h — carte mémoire & interruptions MT8189 / Tarkin (CM1406).
 *
 * Valeurs [DÉMONTRÉ] extraites des DTS amont (GPL-2.0 OR MIT, Google 2025) :
 *   arch/arm64/boot/dts/mediatek/mt8189.dtsi
 *   arch/arm64/boot/dts/mediatek/mt8189-skywalker.dtsi
 *   arch/arm64/boot/dts/mediatek/mt8189-skywalker-tarkin.dts (+ overlays cm1406)
 * Aucune valeur n'est devinée : chaque ligne cite son nœud source.
 * Les adresses sont physiques ; les SPI sont les numéros GIC_SPI des DTS.
 */
#pragma once
#include <stdint.h>

namespace cm1406 {

/* --- CPU : 6x Cortex-A55 @2.0 GHz (cpu0..5, reg 0x000..0x500) +
 *     2x Cortex-A78 (cpu6..7, reg 0x600/0x700 ; clock-frequency 3.0 GHz dans le DTS) [DÉMONTRÉ] */
inline constexpr uint64_t kDramBase      = 0x40000000ull;  /* memory@40000000, taille remplie par le bootloader */
inline constexpr uint32_t kCpuCount    = 8;
inline constexpr uint32_t kLittleCount = 6;                /* A55, cluster0 */
inline constexpr uint32_t kBigCount    = 2;                /* A78, cluster1 */

/* --- GICv3 (gic: interrupt-controller@c000000) --- */
inline constexpr uint64_t kGicDistBase  = 0x0c000000ull;   /* distributor, 0x40000 */
inline constexpr uint64_t kGicDistSize  = 0x40000ull;
inline constexpr uint64_t kGicRedistBase = 0x0c400000ull;  /* redistributor, 0x200000 */
inline constexpr uint64_t kGicRedistSize = 0x200000ull;
inline constexpr uint32_t kGicMaintenancePpi = 9;          /* interrupts = <GIC_PPI 9 ...> */
/* Timer arch. : PPI 13 phys secure, 14 phys non-secure, 11 virt, 10 hyp [DÉMONTRÉ timer node] */
inline constexpr uint32_t kTimerPpiPhys = 14;
inline constexpr uint32_t kTimerPpiVirt = 11;

/* --- UART debug (uart0: serial@11001000, GPIO31 UTXD0 / GPIO32 URXD0) --- */
inline constexpr uint64_t kUart0Base = 0x11001000ull;
inline constexpr uint32_t kUart0Spi  = 397;

/* --- Contrôleur horloge/reset systèmes --- */
inline constexpr uint64_t kTopckgenBase  = 0x10000000ull;  /* mediatek,mt8189-topckgen */
inline constexpr uint64_t kInfraAoBase   = 0x10001000ull;  /* mediatek,mt8189-infra-ao */
inline constexpr uint64_t kApmixedBase   = 0x1000c000ull;  /* mediatek,mt8189-apmixedsys */
inline constexpr uint64_t kPinctrlBase   = 0x10005000ull;  /* mediatek,mt8189-pinctrl (+ banques) */
inline constexpr uint64_t kScpsysBase    = 0x1c001000ull;  /* mediatek,mt8189-scpsys */

/* --- Infrastructure SoC [DÉMONTRÉ mt8189.dtsi / skywalker.dtsi] --- */
inline constexpr uint32_t kPinctrlSize    = 0x1000;  /* fenêtre principale pio@10005000 (+9 fenêtres de banques) */
inline constexpr uint64_t kGceBase        = 0x1e980000ull; inline constexpr uint32_t kGceSize = 0x4000; inline constexpr uint32_t kGceSpi = 290; /* mediatek,mt8189-gce (CMDQ) */
inline constexpr uint64_t kLvtsBase       = 0x10315000ull; inline constexpr uint32_t kLvtsSize = 0x1000; inline constexpr uint32_t kLvtsSpi = 218;
inline constexpr uint64_t kLvts1Base      = 0x10316000ull; inline constexpr uint32_t kLvts1Spi = 219; /* 2e banque LVTS */
inline constexpr uint64_t kMmIommuBase    = 0x1e802000ull; inline constexpr uint32_t kMmIommuSize = 0x5000; inline constexpr uint32_t kMmIommuSpi0 = 278; /* SPI 278..282, mediatek,mt8189-iommu-mm */
inline constexpr uint64_t kSmiCommon0Base = 0x1e801000ull; inline constexpr uint64_t kSmiCommon1Base = 0x1e807000ull; inline constexpr uint32_t kSmiCommonSize = 0x1000; /* common-id 0/1 */
inline constexpr uint32_t kSdSize         = 0x1000;  /* mmc1@11240000 (kSdBase) — status=disabled dans mt8189.dtsi */
inline constexpr uint32_t kUfsSize        = 0x2300;  /* ufshci@112b0000 (kUfsBase) — status=disabled dans mt8189.dtsi */
inline constexpr uint64_t kWdtBase       = 0x1c00a000ull;  /* mediatek,mt8189-wdt */
inline constexpr uint64_t kIommuInfra0   = 0x10330000ull;  /* SPI 553 */
inline constexpr uint64_t kIommuInfra1   = 0x1033a000ull;  /* SPI 543 */

/* --- SPI (mediatek,mt8189-spi) : spi0 porte cros_ec, spi1 porte l'EC fingerprint --- */
inline constexpr uint64_t kSpi0Base = 0x11010800ull;  inline constexpr uint32_t kSpi0Spi = 459; /* -> google,cros-ec-spi GPIO132 */
inline constexpr uint64_t kSpi1Base = 0x11011800ull;  inline constexpr uint32_t kSpi1Spi = 460; /* -> google,cros-ec-fp  GPIO129 */
inline constexpr uint64_t kSpi2Base = 0x11012800ull;  inline constexpr uint32_t kSpi2Spi = 461;
inline constexpr uint64_t kSpi3Base = 0x11013800ull;  inline constexpr uint32_t kSpi3Spi = 462;
inline constexpr uint64_t kSpi4Base = 0x11014800ull;  inline constexpr uint32_t kSpi4Spi = 463;

/* --- I2C (mediatek,mt8188-i2c) --- */
inline constexpr uint64_t kI2c0Base = 0x11c20000ull;  inline constexpr uint32_t kI2c0Spi = 274; /* SCP sensor bus */
inline constexpr uint64_t kI2c1Base = 0x11c21000ull;  inline constexpr uint32_t kI2c1Spi = 275;
inline constexpr uint64_t kI2c2Base = 0x11b20000ull;  inline constexpr uint32_t kI2c2Spi = 276; /* AP audio : RT5650@0x1a (Tarkin) */
inline constexpr uint64_t kI2c3Base = 0x11d70000ull;  inline constexpr uint32_t kI2c3Spi = 277; /* AP TPM : ti50@0x50 */
inline constexpr uint64_t kI2c4Base = 0x11d71000ull;  inline constexpr uint32_t kI2c4Spi = 208; /* AP touchscreen (overlay Tarkin) */
inline constexpr uint64_t kI2c5Base = 0x11d72000ull;  inline constexpr uint32_t kI2c5Spi = 209; /* AP SAR sx9324@0x28 (désactivé Tarkin) */
inline constexpr uint64_t kI2c6Base = 0x11d73000ull;  inline constexpr uint32_t kI2c6Spi = 210; /* AP HDMI : ite,it61620@0x58 */
inline constexpr uint64_t kI2c7Base = 0x11f30000ull;  inline constexpr uint32_t kI2c7Spi = 211; /* AP touchpad (hid-over-i2c / elan) */
inline constexpr uint64_t kI2c8Base = 0x11f31000ull;  inline constexpr uint32_t kI2c8Spi = 212;

/* Périphériques I2C Tarkin [DÉMONTRÉ tarkin.dts + overlays] */
inline constexpr uint32_t kCodecAddr     = 0x1a;  /* realtek,rt5650, bus ap_i2c_aud (i2c2) */
inline constexpr uint32_t kTpmAddr       = 0x50;  /* google,ti50 */
inline constexpr uint32_t kHdmiBridgeAddr = 0x58; /* ite,it61620 */
inline constexpr uint32_t kTouchscreenElanAddr   = 0x10; /* elan,ekth3500 (overlay touchscreen) */
inline constexpr uint32_t kTouchscreenParadeAddr = 0x24; /* parade,tc3408 (overlay touchscreen) */
inline constexpr uint32_t kTrackpadElanAddr      = 0x2c; /* elan,ekth3000 (tarkin.dts) */
inline constexpr uint32_t kTrackpadPixartAddr    = 0x15; /* trackpad@15 base skywalker hid-over-i2c */
inline constexpr uint32_t kBatteryAddr   = 0x0f;  /* sbs-battery via tunnel EC (remote-bus 4) */

/* GPIO Tarkin critiques [DÉMONTRÉ gpio-line-names tarkin.dts] */
inline constexpr uint32_t kGpioHpInt     = 4;    /* HP_INT_ODL (jack RT5650) */
inline constexpr uint32_t kGpioEdpBlEn   = 13;   /* EDP_BL_EN_1V8 (enable-gpios du backlight, skywalker.dtsi) */
inline constexpr uint32_t kGpioEdpPwr    = 25;   /* EN_PP3300_EDP_X [DÉMONTRÉ tarkin.dts — docs/HARDWARE.md] */
inline constexpr uint32_t kGpioEdpHpd    = 28;   /* HPD panneau eDP [DÉMONTRÉ tarkin.dts — docs/HARDWARE.md] */
inline constexpr uint32_t kGpioTchscrInt = 15;   /* TCHSCR_INT_1V8_ODL */
inline constexpr uint32_t kGpioCodecPwr  = 30;   /* CODEC_PWR_SOC_EN */
inline constexpr uint32_t kGpioEcInt     = 132;  /* EC_AP_INT_ODL */
inline constexpr uint32_t kGpioTrackpadInt = 125;/* TCHPAD_INT_ODL */
inline constexpr uint32_t kGpioTchscrRst = 126;  /* TCHSCR_RST_1V8_L */
inline constexpr uint32_t kGpioHdmiRst   = 127;  /* AP_HDMI_RST_ODL */
inline constexpr uint32_t kGpioHdmiInt   = 128;  /* HDMI_AP_INT_ODL */
inline constexpr uint32_t kGpioWifiKill  = 146;  /* WIFI_KILL_1V8_L */
inline constexpr uint32_t kGpioBtKill    = 145;  /* BT_KILL_1V8_L */

/* --- USB xHCI (mediatek,mt8189-xhci) : mac + ippc, IRQ host = SPI, wakeup = GPIO pio --- */
inline constexpr uint64_t kXhci0Base = 0x11200000ull; inline constexpr uint32_t kXhci0Spi = 385; /* SSUSB0, u3port0 désactivé (Skywalker) */
inline constexpr uint64_t kXhci1Base = 0x11210000ull; inline constexpr uint32_t kXhci1Spi = 386; /* SSUSB1 */
inline constexpr uint64_t kXhci2Base = 0x11220000ull; inline constexpr uint32_t kXhci2Spi = 472; /* SSUSB2, pp3300_ucam_x (caméra) */
inline constexpr uint64_t kXhci3Base = 0x11260000ull; inline constexpr uint32_t kXhci3Spi = 473; /* SSUSB3 + hub usbbda,411/5411 */
inline constexpr uint64_t kXhci4Base = 0x11270000ull; inline constexpr uint32_t kXhci4Spi = 474; /* SSUSB4, Bluetooth interne */
inline constexpr uint64_t kXhciMacSize = 0x1000ull;
inline constexpr uint64_t kXhci3MacSize = 0x2e00ull;  /* xhci3 fait exception : 0x2e00 */

/* --- eMMC interne (mmc0: mmc@11230000, MSDC, bus-width 8, HS200 200 MHz) --- */
inline constexpr uint64_t kEmmcBase  = 0x11230000ull; inline constexpr uint32_t kEmmcSpi = 387;
inline constexpr uint64_t kEmmcPhyBase = 0x11e70000ull;
/* --- SD (mmc1) : désactivé sur Tarkin --- */
inline constexpr uint64_t kSdBase = 0x11240000ull; inline constexpr uint32_t kSdSpi = 388;
/* --- UFS (ufshci@112b0000) : désactivé sur Tarkin (&ufshci status=disabled) --- */
inline constexpr uint64_t kUfsBase = 0x112b0000ull; inline constexpr uint32_t kUfsSpi = 393;

/* --- PCIe (pcie@112f0000) : MT7925 Wi-Fi 7 ; fenêtre MMIO 0x30000000 + 0x4000000 --- */
inline constexpr uint64_t kPcieBase = 0x112f0000ull; inline constexpr uint32_t kPcieSpi = 467;
inline constexpr uint64_t kPcieMmioBase = 0x30000000ull;
inline constexpr uint64_t kPcieMmioSize = 0x4000000ull;
inline constexpr uint32_t kPcieGpioWake = 48, kPcieGpioPerst = 49, kPcieGpioClkreq = 50;

/* --- GPU Mali-G57 Valhall JM (gpu@13000000) --- */
inline constexpr uint64_t kGpuBase = 0x13000000ull; inline constexpr uint64_t kGpuSize = 0x4000ull;
inline constexpr uint32_t kGpuSpiJob = 271, kGpuSpiMmu = 270, kGpuSpiGpu = 269;
inline constexpr const char* kGpuCompatible = "arm,mali-valhall-jm"; /* + mediatek,mt8189-mali */

/* --- Affichage ---
 * Interne : eDP 4 voies HBR2 (5.4 Gbps/lane) via edp-tx@11b70000 (SPI 380),
 *           panneau `edp-panel` sur aux-bus, alimenté pp3300_edp_x (GPIO25),
 *           backlight pwm-backlight sur disp_pwm0@1100e000 (SPI 471), 0..1023, défaut 576.
 * Externe : DSI0@14016000 (SPI 326) -> bridge ITE IT61620 (I2C6 @0x58, 4 voies DSI)
 *           -> connecteur hdmi-connector. DP-TX@11b60000 (SPI 199) pour USB-C DP. */
inline constexpr uint64_t kEdpTxBase  = 0x11b70000ull; inline constexpr uint32_t kEdpTxSpi = 380;
inline constexpr uint64_t kDpTxBase   = 0x11b60000ull; inline constexpr uint32_t kDpTxSpi = 199;
inline constexpr uint64_t kDpTxSize   = 0x5000ull;    /* mt8189.dtsi dp-tx@11b60000 */
inline constexpr uint64_t kDsi0Base   = 0x14016000ull; inline constexpr uint32_t kDsi0Spi = 326;
inline constexpr uint64_t kDsi0Size   = 0x1000ull;    /* mt8189.dtsi dsi@14016000 */

/* --- Pipeline d'affichage MT8189 (mt8189.dtsi, compatible mediatek,mt8189-disp-*) [DÉMONTRÉ] ---
 * Pas de nœud mdp@ sur MT8189 : la composition passe par OVL/RDMA sous
 * MMSYS (0x14000000), pilotée par le mutex et le GCE (CMDQ). */
inline constexpr uint64_t kMmsysBase      = 0x14000000ull; inline constexpr uint32_t kMmsysSize      = 0x1000;
inline constexpr uint64_t kDispMutexBase  = 0x14001000ull; inline constexpr uint32_t kDispMutexSpi   = 332;
inline constexpr uint64_t kDispOvl0Base   = 0x14002000ull; inline constexpr uint32_t kDispOvl0Spi    = 302; /* disp_ovl0_4l */
inline constexpr uint64_t kDispOvl1Base   = 0x14003000ull; inline constexpr uint32_t kDispOvl1Spi    = 304; /* disp_ovl1_4l */
inline constexpr uint64_t kDispRdma0Base  = 0x14006000ull; inline constexpr uint32_t kDispRdma0Spi   = 308;
inline constexpr uint64_t kDispRdma1Base  = 0x14007000ull; inline constexpr uint32_t kDispRdma1Spi   = 309;
inline constexpr uint64_t kDispColorBase  = 0x14008000ull; inline constexpr uint32_t kDispColorSpi   = 310;
inline constexpr uint64_t kDispCcorrBase  = 0x1400a000ull; inline constexpr uint32_t kDispCcorrSpi   = 312;
inline constexpr uint64_t kDispAalBase    = 0x1400e000ull; inline constexpr uint32_t kDispAalSpi     = 316;
inline constexpr uint64_t kDispGammaBase  = 0x14010000ull; inline constexpr uint32_t kDispGammaSpi   = 318;
inline constexpr uint64_t kDispDitherBase = 0x14012000ull; inline constexpr uint32_t kDispDitherSpi  = 320;
inline constexpr uint32_t kDispCompSize   = 0x1000;   /* chaque bloc disp-* du DTS */
inline constexpr uint64_t kDispPwmBase = 0x1100e000ull; inline constexpr uint32_t kDispPwmSpi = 471;
inline constexpr uint32_t kEdpMaxLanes = 4;
inline constexpr uint32_t kEdpMaxLinkrateMhz = 5400;
inline constexpr uint32_t kBacklightPeriodNs = 500000;   /* pwms = <&disp_pwm0 0 500000> -> 2 kHz */
inline constexpr uint32_t kBacklightMax = 1023;          /* brightness-levels <0 1023> */
inline constexpr uint32_t kBacklightDefault = 576;

/* --- Audio AFE (mt8189-afe-pcm@11050000, SPI 392) + RT5650 I2SOUT0/I2SIN0 (Tarkin) --- */
inline constexpr uint64_t kAfeBase = 0x11050000ull; inline constexpr uint32_t kAfeSpi = 392;
inline constexpr uint64_t kAfeDmaReservedBase = 0x60000000ull; /* afe_dma_mem_reserved (mt8189.dtsi) */
inline constexpr uint64_t kAfeDmaReservedSize = 0x2900000ull;

/* --- SCP (firmware mediatek/mt8189/scp.img, région scp@50000000 taille 0x2900000 côté Skywalker) --- */
inline constexpr uint64_t kScpReservedBase = 0x50000000ull;
inline constexpr uint64_t kScpReservedSize = 0x2900000ull;

/* --- Divers --- */
inline constexpr uint64_t kNorFlashBase = 0x11018000ull; /* INTERFACE SPI NOR du BIOS : NE JAMAIS toucher */
inline constexpr uint32_t kOsc26Mhz = 26000000;          /* clk26m fixed-clock */
inline constexpr uint32_t kOsc32Khz = 32000;             /* clk32k */

} // namespace cm1406
