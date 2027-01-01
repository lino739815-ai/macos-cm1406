/* SPDX-License-Identifier: MIT */
/* Restauration complète du TX eDP MT8189 après handoff depthcharge.
 *
 * Pourquoi ce n'est pas un simple dé-mute : au handoff, depthcharge
 * appelle mtk_edp_tx_disable() (mute ENC0_CTRL/SECURE_REG11,
 * TOP_PWR_STATE=0, override PHY_CTRL) puis coupe le rail panneau
 * 3,3 V (panel_boe_nv140fhm). Le panneau, réalimenté, ne peut pas
 * reprendre l'ancien lien : il faut ré-entraîner. Le retour terrain
 * (PR #41 : dé-mute + TOP_PWR=1) est resté noir, ce qui confirme
 * que l'état TX/PHY/liens ne survit pas à la coupure.
 *
 * Cette fonction rejoue donc, au niveau registres, la montée en
 * puissance eDP du firmware MT8189 (coreboot) : réglages initiaux
 * TX, réglages digitaux, init+réglage PHY (TX lane/rate), réglages
 * AUX, reset digital, attente HPD, capacités DPCD, EDID lu via AUX,
 * link training (TPS1 -> clock recovery, TPS2/3/4 -> channel EQ,
 * swing/preemphasis AUX+PHY, avec baisses de débit/lanes en repli),
 * puis MSA/MISC/TU et dé-mute (différé à cm1406_edp_enable).
 *
 * Faits matériels (réimplémentation originale, aucun code copié ;
 * fichiers coreboot GPL-2.0-or-MIT consultés pour les offsets et
 * l'ordre des opérations) :
 *  - coreboot src/soc/mediatek/common/dp/dptx_common.c (init Port,
 *    caps, EDID, training orchestration, TU/MSA/MISC),
 *    dptx_v2.c (séquences TPS/CR/EQ), dptx_hal_v2.c + dptx_hal_common.c
 *    (registres init/digital/phy/aux, primitives AUX), dptx_hal.c
 *    MT8189 (lanes/swing), dptx.h MT8189 (horloge AUX 26 MHz),
 *    include/soc/addressmap.h (bases 0x11B70000 / 0x11E10000),
 *    src/lib/edid.c (décodage du timing détaillé EDID, défauts
 *    d'interprétation coreboot inclus : on programme alors les
 *    mêmes registres MSA que le firmware).
 *  - depthcharge src/drivers/video/mtk_edp.c (séquence d'arrêt
 *    dont sont issus les bits de mute inversés ici).
 *
 * Journaux UART0 : chaque phase laisse une ligne `edp_*=...` ou
 * `edp_<phase>=OK/FAIL` pour localiser une panne sans adaptateur
 * série... (le journal reste le verdict fiable, l'écran la preuve).
 */
#include "edp.h"
#include "uart.h"

#define BIT(n) (1u << (n))

#define EDP_BASE   0x11B70000u
#define PHY_BASE   0x11E10000u
#define CKSYS_BASE 0x10000000u

/* Registres TX (offsets dans la base eDP) */
#define TX_TOP_PWR        0x2000u   /* bits[1:0]=3 : alimentation TX */
#define TX_TOP_SWING_EMP  0x2004u
#define TX_TOP_APB_WSTRB  0x2010u   /* 0x11/0x12 pour écritures octet */
#define TX_TOP_RST_PROBE  0x2020u
#define TX_TOP_IRQ_MASK   0x202Cu
#define TX_TOP_SW2_RESET  0x200Cu
#define TX_CLKGEN0        0x2074u
#define ENC0_CTRL         0x3000u   /* bits3:2 mute vidéo, bits1:0 lanes-1 */
#define ENC0_CTRL1        0x3004u
#define ENC0_3034         0x3034u
#define ENC0_MISC0        0x3034u
#define ENC0_MISC1        0x303Cu
#define ENC0_3040         0x3040u
#define ENC0_304C         0x304Cu
#define ENC0_3030         0x3030u
#define ENC0_3028         0x3028u
#define ENC0_302C         0x302Cu
#define TX_SECURE11       0x402Cu   /* bits4:3 mute vidéo (registre "sécurisé") */
#define TRANS_3400        0x3400u   /* bits15:12 patterns TPS */
#define TRANS_3404        0x3404u   /* bit0 scramble */
#define TRANS_340C        0x340Cu   /* bit13 reset digital */
#define TRANS_3418        0x3418u   /* bits7:5 masque IRQ HPD */
#define TRANS_342C        0x342Cu
#define TRANS_34A4        0x34A4u
#define TRANS_3540        0x3540u
#define TRANS_3580        0x3580u   /* bits11:8 override idle pattern */
#define TRANS_35F0        0x35F0u
/* AUX TX */
#define AUX_360C          0x360Cu
#define AUX_3614          0x3614u
#define AUX_3620          0x3620u
#define AUX_3624          0x3624u   /* nibble bas : code de réponse */
#define AUX_3628          0x3628u
#define AUX_362C          0x362Cu
#define AUX_3630          0x3630u   /* bit3 : déclenchement requête */
#define AUX_3634          0x3634u
#define AUX_3640          0x3640u   /* bits IRQ : 0x40 complet, 0x01 timeout */
#define AUX_3644          0x3644u
#define AUX_3648          0x3648u
#define AUX_364C          0x364Cu   /* bit15 : HPD haut */
#define AUX_3650          0x3650u
#define AUX_3658          0x3658u
#define AUX_366C          0x366Cu
#define AUX_367C          0x367Cu
#define AUX_3690          0x3690u
#define AUX_36A0          0x36A0u
#define AUX_3704          0x3704u
#define AUX_3708          0x3708u
#define AUX_37A0          0x37A0u
#define AUX_37C8          0x37C8u
#define ENC4P_3F04        0x3F04u
#define ENC4P_3F08        0x3F08u
#define ENC4P_3F0C        0x3F0Cu
#define ENC4P_3F10        0x3F10u
#define ENC4P_3F28        0x3F28u
#define ENC4P_3F44        0x3F44u   /* override alimentation PHY */
#define ENC4P_3F80        0x3F80u
#define ENC4P_3FF8        0x3FF8u   /* bit6 : PHY state, bits 13:9 XTAL PSR */
#define ENC1_3300         0x3300u
#define ENC1_3364         0x3364u
#define ENC1_3368         0x3368u
#define ENC1_33C0         0x33C0u
#define ENC1_33C4         0x33C4u
#define ENC0_31EC         0x31ECu

/* Registres PHY (base séparée) */
#define PHY_LAN0_DIG      0x1000u   /* +0x18 : driving force (swing/preemph) */
#define PHY_LAN1_DIG      0x1100u
#define PHY_LAN2_DIG      0x1200u
#define PHY_LAN3_DIG      0x1300u
#define PHY_GLB           0x1400u
#define PHY_IPMUX         0x1498u   /* GLB+0x98 */
#define PHY_GLB_10        0x1410u   /* GLB+0x10 */
#define PHY_PLL_CTL1      0x1414u   /* bit8 : SSC */
#define PHY_SW_RST        0x1438u   /* bit0 */
#define PHY_TXRATE        0x143Cu   /* 0=RBR 1=HBR 2=HBR2 3=HBR3 */
#define PHY_GLB_LANES     0x1444u   /* GLB+0x44 bits7:4 lanes masquées */
#define PHY_GLB_STAT02    0x1488u   /* bit0 : AUX LDO prêt */

/* Commandes AUX */
#define AUX_I2C_WR        0x0u
#define AUX_I2C_RD        0x1u
#define AUX_I2C_WR_MOT    0x4u
#define AUX_I2C_RD_MOT    0x5u
#define AUX_NATIVE_WR     0x8u
#define AUX_NATIVE_RD     0x9u
#define AUX_MAX_PAYLOAD   16u

/* DPCD */
#define DPCD_REV          0x000u
#define DPCD_MAX_RATE     0x001u
#define DPCD_MAX_LANES    0x002u
#define DPCD_LINK_BW      0x100u
#define DPCD_LANE_COUNT   0x101u
#define DPCD_TRAIN_PAT    0x102u
#define DPCD_TRAIN_SET    0x103u
#define DPCD_SPREAD_AMP   0x107u
#define DPCD_LINK_STATUS  0x202u
#define DPCD_ADJUST_REQ   0x206u
#define DPCD_POWER        0x600u
#define LINKRATE_RBR      0x06u
#define LINKRATE_HBR      0x0Au
#define LINKRATE_HBR2     0x14u
#define LINKRATE_HBR3     0x1Eu

struct video_mode {
    uint32_t pixel_clock_khz;
    uint32_t ha, va, hbl, vbl, hso, vso, hspw, vspw, hborder, vborder;
};

static struct {
    uint8_t rx_cap[15];
    uint8_t dpcd_rev;
    uint8_t linkrate;      /* valeur DPCD courante (0x14 = HBR2 …) */
    uint8_t lanes;
    int sink_ssc;
    int tps3, tps4;
    struct video_mode mode;
    int edid_ok;
    int trained;
} S;

static volatile uint32_t *r32(uint32_t base, uint32_t off) {
    return (volatile uint32_t *)(uintptr_t)(base + off);
}
static uint32_t tx_rd(uint32_t off) { return *r32(EDP_BASE, off); }
static void tx_mask(uint32_t off, uint32_t val, uint32_t mask) {
    *r32(EDP_BASE, off) = (tx_rd(off) & ~mask) | (val & mask);
}
static void phy_mask(uint32_t off, uint32_t val, uint32_t mask) {
    volatile uint32_t *r = r32(PHY_BASE, off);
    *r = (*r & ~mask) | (val & mask);
}
static void phy_write(uint32_t off, uint32_t val) { *r32(PHY_BASE, off) = val; }

/* Écriture octet du domaine « APB sécurisé » : strobe WSTRB puis RMW
 * 32 bits (0x11 registre pair, 0x12 registre impair décalé d'un octet),
 * comme le fait le HAL firmware (mtk_dp_write_byte). */
static void tx_write_byte(uint32_t off, uint32_t val, uint32_t mask8) {
    if (off & 1u) {
        *r32(EDP_BASE, TX_TOP_APB_WSTRB) = 0x12;
        tx_mask(off - 1, val << 8, mask8 << 8);
    } else {
        *r32(EDP_BASE, TX_TOP_APB_WSTRB) = 0x11;
        tx_mask(off, val, mask8);
    }
    *r32(EDP_BASE, TX_TOP_APB_WSTRB) = 0;
}

static void delay_us(uint32_t us) {
    uint64_t freq, start, now;
    __asm__ volatile("mrs %0, CNTFRQ_EL0" : "=r"(freq));
    if (freq == 0) return;
    __asm__ volatile("mrs %0, CNTPCT_EL0" : "=r"(start));
    uint64_t ticks = (freq / 1000000) * us;
    do {
        __asm__ volatile("mrs %0, CNTPCT_EL0" : "=r"(now));
    } while (now - start < ticks);
}
static void delay_ms(uint32_t ms) {
    for (uint32_t i = 0; i < ms; i++) delay_us(1000);
}

static void log_kv(const char *key, uint64_t v) {
    cm1406_uart_puts(key);
    cm1406_uart_puts("=0x");
    cm1406_uart_hex64(v);
    cm1406_uart_puts("\n");
}
static int hpd_high(void) { return (tx_rd(AUX_364C) & 0x8000u) != 0; }

/* ---------------- primitives AUX ---------------- */
static int aux_read_once(uint8_t cmd, uint32_t addr, uint32_t len, uint8_t *buf) {
    if (len > AUX_MAX_PAYLOAD) return 0;
    tx_write_byte(AUX_3640, 0x7F, 0xFF);
    tx_write_byte(AUX_3650 + 1, 0x01, 0xFF);
    tx_write_byte(AUX_3644, cmd, 0xFF);
    tx_mask(AUX_3648, addr & 0xFFFFu, 0xFFFFu);
    tx_write_byte(AUX_364C, (addr >> 16) & 0xF, 0xFF);
    if (len > 0) {
        tx_mask(AUX_3650, (len - 1) << 12, 0xF000u);
        tx_write_byte(AUX_362C, 0x00, 0xFF);
    }
    if ((cmd == AUX_I2C_RD || cmd == AUX_I2C_RD_MOT) && len == 0)
        tx_mask(AUX_362C, 0x1u, 0x1u);
    tx_mask(AUX_3630, 0x8u, 0x8u);

    uint32_t status = 0;
    for (uint32_t waited = 0; waited < 5000; waited += 10) {
        status = tx_rd(AUX_3640) & 0xFFu;
        if (status & (0x40u | 0x01u)) break;
        delay_us(10);
    }
    int complete = (status & 0x40u) != 0;
    uint32_t reply = tx_rd(AUX_3624) & 0xF;
    if (!complete || reply != 0) {
        tx_mask(AUX_3650, 0x100u, 0x100u);
        tx_write_byte(AUX_3640, 0x7F, 0xFF);
        return 0;
    }
    if (len > 0 && buf) {
        tx_mask(AUX_3620, 0, 0x200u);
        for (uint32_t i = 0; i < len; i++) {
            tx_mask(AUX_3620, 0x100u, 0x100u);
            buf[i] = (uint8_t)(tx_rd(AUX_3620) & 0xFFu);
        }
    }
    tx_mask(AUX_3650, 0x100u, 0x100u);
    tx_write_byte(AUX_3640, 0x7F, 0xFF);
    return 1;
}

static int aux_write_once(uint8_t cmd, uint32_t addr, uint32_t len, const uint8_t *data) {
    if (len > AUX_MAX_PAYLOAD) return 0;
    tx_write_byte(AUX_3704, 0x04, 0x04);
    tx_write_byte(AUX_3650 + 1, 0x01, 0xFF);
    tx_write_byte(AUX_3640, 0x7F, 0xFF);
    tx_write_byte(AUX_3650 + 1, 0x01, 0xFF);
    tx_write_byte(AUX_3644, cmd, 0xFF);
    tx_write_byte(AUX_3648, addr & 0xFFu, 0xFF);
    tx_write_byte(AUX_3648 + 1, (addr >> 8) & 0xFFu, 0xFF);
    tx_write_byte(AUX_364C, (addr >> 16) & 0xF, 0xFF);
    if (len > 0) {
        tx_write_byte(AUX_362C, 0x00, 0xFF);
        for (uint32_t i = 0; i < (len + 1) / 2; i++)
            for (uint32_t j = 0; j < 2; j++)
                if (i * 2 + j < len)
                    tx_write_byte(AUX_3708 + i * 4 + j, data[i * 2 + j], 0xFF);
        tx_write_byte(AUX_3650 + 1, ((len - 1) & 0xF) << 4, 0xFF);
    } else {
        tx_write_byte(AUX_362C, 0x01, 0xFF);
    }
    tx_write_byte(AUX_3704, 0x02, 0x02);
    tx_write_byte(AUX_3630, 0x08, 0xFF);

    int complete = 0;
    for (uint32_t n = 20000; n > 0; n--) {
        uint32_t st = tx_rd(AUX_3640) & 0xFFu;
        if (st & 0x40u) { complete = 1; break; }
        if (st & 0x01u) break;
        delay_us(100);
    }
    uint32_t reply = tx_rd(AUX_3624) & 0xF;
    if (!complete || reply != 0) {
        tx_write_byte(AUX_3650 + 1, 0x01, 0xFF);
        tx_write_byte(AUX_3640, 0x7F, 0xFF);
        return 0;
    }
    tx_write_byte(AUX_3650 + 1, 0x01, 0xFF);
    if (len == 0) tx_write_byte(AUX_362C, 0x00, 0xFF);
    tx_write_byte(AUX_3640, 0x7F, 0xFF);
    return 1;
}

static int aux_read(uint8_t cmd, uint32_t addr, uint32_t len, uint8_t *buf) {
    for (uint32_t off = 0; off < len; ) {
        uint32_t chunk = len - off;
        if (chunk > AUX_MAX_PAYLOAD) chunk = AUX_MAX_PAYLOAD;
        int ok = 0;
        for (int t = 0; t < 7 && !ok; t++) {
            ok = aux_read_once(cmd, addr + off, chunk, buf ? buf + off : buf);
            if (!ok) delay_us(100);
        }
        if (!ok) return 0;
        off += chunk;
    }
    if (len == 0) {  /* transaction vide : terminaison I2C, un essai suffit */
        for (int t = 0; t < 7; t++)
            if (aux_read_once(cmd, addr, 0, buf)) return 1;
        return 0;
    }
    return 1;
}

static int aux_write(uint8_t cmd, uint32_t addr, uint32_t len, const uint8_t *data) {
    for (uint32_t off = 0; off < len; ) {
        uint32_t chunk = len - off;
        if (chunk > AUX_MAX_PAYLOAD) chunk = AUX_MAX_PAYLOAD;
        int ok = 0;
        for (int t = 0; t < 7 && !ok; t++) {
            ok = aux_write_once(cmd, addr + off, chunk, data + off);
            if (!ok) delay_us(100);
        }
        if (!ok) return 0;
        off += chunk;
    }
    return 1;
}

static int aux_wr8(uint32_t addr, uint8_t v) {
    return aux_write(AUX_NATIVE_WR, addr, 1, &v);
}

/* ---------------- réglages TX/PHY (init du firmware) ---------------- */
static void phy_set_lanes(uint32_t lanes) {
    uint32_t val = (lanes >= 4) ? 0xF0u : (lanes >= 3) ? 0x70u :
                   (lanes == 2) ? 0x30u : 0x10u;
    phy_mask(PHY_GLB_LANES, val, 0xF0u);
}
static void phy_set_txrate(uint8_t dpcd_rate) {
    uint32_t v = (dpcd_rate == LINKRATE_RBR) ? 0 :
                 (dpcd_rate == LINKRATE_HBR) ? 1 :
                 (dpcd_rate == LINKRATE_HBR3) ? 3 : 2;   /* HBR2 défaut */
    phy_write(PHY_TXRATE, v);
}
static void phy_setting(void) {
    phy_set_lanes(S.lanes);
    phy_set_txrate(S.linkrate);
    tx_mask(ENC4P_3FF8, 0x40u, 0x40u);
    tx_mask(TX_TOP_PWR, 0x3u, 0x3u);
}
static void ssc_en(int on) {
    phy_mask(PHY_PLL_CTL1, on ? 0x100u : 0, 0x100u);
    delay_ms(1);
}

static void init_port(void) {
    /* idle pattern d'abord (écriture octet 0x3581 = 0xF) */
    tx_write_byte(0x3581, 0x0F, 0x0F);
    /* init_setting */
    tx_mask(TX_TOP_PWR, 0x3u, 0x3u);
    tx_mask(0x3540, 0x8u, 0x8u);
    tx_mask(0x342C, 0x68u, 0xFFu);
    tx_mask(ENC0_31EC, 0x10u, 0x10u);
    tx_mask(ENC0_304C, 0, 0x100u);
    tx_mask(ENC0_304C, 0x8u, 0x8u);
    tx_mask(ENC4P_3F04, 0, 0xFFFFu);
    tx_mask(ENC4P_3F08, 0x8u, 0x8u);
    tx_mask(ENC4P_3F0C, 0x2u, 0x2u);
    tx_mask(ENC4P_3F10, 0x8u, 0x8u);
    tx_mask(ENC1_33C0, 0, 0xF000u);
    tx_mask(ENC1_33C0, 0x80u, 0x80u);
    tx_mask(ENC1_33C4, 0x20u, 0x60u);
    tx_mask(ENC4P_3F28, 0x28u, 0x3Cu);
    tx_mask(TX_TOP_RST_PROBE, 0x9100FFu, 0x9100FFu);
    tx_mask(TX_TOP_IRQ_MASK, 0x1u | 0x2u, 0x1u | 0x2u);
    /* aux_setting */
    tx_mask(AUX_360C, 0x1D0Cu, 0x1FFFu);
    tx_mask(AUX_3658, 0, 0x1u);
    tx_mask(AUX_36A0, 0xFFFCu, 0xFFFCu);
    tx_mask(AUX_3634, 25u << 8, 0xFF00u);
    tx_mask(AUX_3614, 14u, 0x7Fu);
    tx_mask(AUX_37C8, 0x1u, 0x1u);
    tx_mask(AUX_3690, 0x100u, 0x100u);
    tx_mask(AUX_367C, 5u << 6, 0x3C0u);
    tx_mask(AUX_37A0, 5u << 4, 0xF0u);
    tx_mask(AUX_3690, 0x100u, 0x100u);
    tx_mask(ENC4P_3FF8, 25u << 9, 0x3E00u);
    tx_mask(AUX_366C, 0x68u << 8, 0xFF00u);
    /* digital_setting */
    tx_mask(ENC0_304C, 0, 0x4u);
    tx_mask(ENC1_3368, 1u << 12, 0x3000u);
    tx_mask(ENC0_3030, 0x800u, 0x800u);
    tx_mask(0x3000, 0x40u, 0x40u);            /* DP I-mode enable */
    tx_mask(ENC0_3030, 0x3FFu, 0x3FFu);
    tx_mask(ENC0_3028, 0, 0x8000u);
    tx_mask(ENC0_302C, 0, 0x8000u);
    tx_mask(ENC0_3034, 0, 0x6u);              /* format RGB444 */
    tx_mask(ENC0_3034, 0x8u, 0x8u);
    tx_mask(ENC0_MISC1, 0, 0x7000u);
    tx_write_byte(ENC0_3034, 1u << 5, 0xE0u); /* profondeur 8 bits */
    tx_write_byte(ENC0_MISC1 + 1, 3u, 0x7u);
    tx_mask(ENC0_CTRL, 0x80u, 0x80u);         /* reset compteur symboles */
    tx_mask(ENC0_CTRL1, 0x4000u, 0x4000u);
    tx_mask(ENC1_3368, 0x2u, 0x6u);
    tx_mask(ENC1_3368, 0x8000u, 0x8000u);
    tx_mask(ENC0_304C, 0, 0x100u);
    tx_mask(ENC0_MISC1, 0x8u, 0x3Fu);         /* départ SRAM vidéo */
    tx_mask(ENC4P_3F80, 0, 0x20u);
    tx_mask(ENC4P_3FF8, 0x40u, 0x40u);
    tx_mask(ENC4P_3FF8, 0x20u, 0x20u);        /* DVO on (override) */
    tx_mask(ENC0_CTRL1, 0x200u, 0x200u);      /* reset encodeur */
    tx_mask(ENC0_CTRL1, 0, 0x200u);
    tx_mask(ENC4P_3FF8, 0xFFu, 0xFFu);
    delay_ms(1);
    /* phy_init */
    phy_mask(PHY_IPMUX, 0, 0x1u);
    phy_mask(PHY_GLB_10, 0x7u, 0x7u);
    ssc_en(0);
    /* phy_setting avec les défauts (HBR2, 4 lanes) */
    phy_setting();
    /* hpd_detect_setting */
    tx_mask(AUX_364C, 0x32u << 4, 0x3F0u);
    /* digital_swreset */
    tx_mask(TRANS_340C, 0x2000u, 0x2000u);
    delay_ms(1);
    tx_mask(TRANS_340C, 0, 0x2000u);
    tx_mask(TX_CLKGEN0, 0xFu, 0xFu);
    /* analog_power_en(true) : bit4 de TOP_RESET_AND_PROBE */
    tx_write_byte(TX_TOP_RST_PROBE, 0, 0x10u);
    delay_ms(1);
    tx_write_byte(TX_TOP_RST_PROBE, 0x10u, 0x10u);
    /* hpd_int_en(true) */
    tx_write_byte(TRANS_3418, 0, 0xE0u);
}

/* ---------------- capacités + EDID ---------------- */
static void reset_aux_ck(void) {
    tx_mask(TX_TOP_SW2_RESET, 0x400u, 0x400u);
    delay_us(50);
    tx_mask(TX_TOP_SW2_RESET, 0, 0x400u);
}
static int panel_power_on_aux(void) {
    uint8_t one = 1;
    for (int t = 0; t < 5; t++) {
        if (aux_write(AUX_NATIVE_WR, DPCD_POWER, 1, &one)) return 1;
        reset_aux_ck();
    }
    return 0;
}

static void check_sinkcap(void) {
    (void)panel_power_on_aux();
    delay_ms(2);
    uint8_t buf[16];
    for (int i = 0; i < 16; i++) buf[i] = 0;
    if (aux_read(AUX_NATIVE_RD, DPCD_REV, 16, buf)) {
        for (int i = 0; i < 15; i++) S.rx_cap[i] = buf[i];
    }
    S.rx_cap[14] &= 0x7F;
    S.dpcd_rev = S.rx_cap[0];
    S.linkrate = S.rx_cap[1];
    if (S.linkrate == 0 || S.linkrate > LINKRATE_HBR3) S.linkrate = LINKRATE_HBR2;
    S.lanes = S.rx_cap[2] & 0x1F;
    if (S.lanes == 0 || S.lanes > 4) S.lanes = 4;
    S.tps3 = (S.rx_cap[2] >> 6) & 1;
    S.tps4 = (S.rx_cap[3] >> 7) & 1;
    S.sink_ssc = (S.rx_cap[3] & 1) != 0;
    uint8_t pwr = 0;
    if (aux_read(AUX_NATIVE_RD, DPCD_POWER, 1, &pwr) && pwr != 1)
        (void)panel_power_on_aux();
    log_kv("edp_sink_rev", S.dpcd_rev);
    log_kv("edp_sink_rate", S.linkrate);
    log_kv("edp_sink_lanes", S.lanes);
    log_kv("edp_sink_ssc", (uint64_t)S.sink_ssc);
}

static int parse_edid_mode(const uint8_t *e, struct video_mode *m) {
    static const uint8_t hdr[8] = { 0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00 };
    for (int i = 0; i < 8; i++) if (e[i] != hdr[i]) return 0;
    const uint8_t *x = e + 54;   /* premier descripteur détaillé */
    uint32_t pc = (uint32_t)x[0] | ((uint32_t)x[1] << 8);
    if (pc == 0) return 0;
    m->pixel_clock_khz = pc * 10;
    m->ha = x[2] + (((uint32_t)x[4] & 0xF0) << 4);
    m->hbl = x[3] + (((uint32_t)x[4] & 0x0F) << 8);
    m->hso = x[8] + (((uint32_t)x[11] & 0xC0) << 2);
    m->hspw = x[9] + (((uint32_t)x[11] & 0x30) << 4);
    m->hborder = x[15];
    m->va = x[5] + (((uint32_t)x[7] & 0xF0) << 4);
    m->vbl = x[6] + (((uint32_t)x[7] & 0x0F) << 8);
    m->vso = ((x[10] >> 4) + (((uint32_t)x[11] & 0x0C) << 2));
    m->vspw = ((x[10] & 0x0F) + (((uint32_t)x[11] & 0x03) << 4));
    m->vborder = x[16];
    return (m->ha >= 640 && m->ha <= 7680 && m->va >= 480 && m->va <= 4320);
}

static int read_edid(void) {
    uint8_t edid[128];
    uint8_t zero = 0;
    for (int i = 0; i < 128; i++) edid[i] = 0;
    if (!aux_write(AUX_I2C_WR | AUX_I2C_WR_MOT, 0x50, 1, &zero)) return 0;
    for (uint32_t off = 0; off < 128; off += AUX_MAX_PAYLOAD)
        if (!aux_read(AUX_I2C_RD | AUX_I2C_WR_MOT, 0x50, AUX_MAX_PAYLOAD, edid + off))
            return 0;
    (void)aux_read(AUX_I2C_RD, 0x50, 0, (uint8_t *)0);
    uint32_t sum = 0;
    for (int i = 0; i < 128; i++) sum += edid[i];
    if ((sum & 0xFF) != 0) { log_kv("edp_edid_checksum", sum & 0xFF); return 0; }
    return parse_edid_mode(edid, &S.mode);
}

/* ---------------- link training ---------------- */
static void train_delay_cr(void) {
    uint32_t rd = S.rx_cap[0x0E] & 0x7F;
    if (rd == 0 || S.dpcd_rev >= 0x14) rd = 1; else rd *= 4;
    delay_ms(rd);
}
static void train_delay_eq(void) {
    uint32_t rd = S.rx_cap[0x0E] & 0x7F;
    if (rd == 0) rd = 1; else rd *= 4;
    delay_ms(rd);
}

static const uint32_t driving_off[4] = {
    PHY_LAN0_DIG + 0x18, PHY_LAN1_DIG + 0x18, PHY_LAN2_DIG + 0x18, PHY_LAN3_DIG + 0x18
};
static void update_swing_preemph(const uint8_t adjust[2]) {
    for (uint32_t lane = 0; lane < S.lanes; lane++) {
        uint32_t idx = lane / 2;
        uint32_t shift = (lane & 1) ? 4 : 0;
        uint32_t swing = (adjust[idx] >> shift) & 0x3;
        uint32_t pre = ((adjust[idx] >> shift) & 0xC) >> 2;
        uint8_t v = (uint8_t)(swing | (pre << 3) |
                              (swing == 3 ? 0x4 : 0) | (pre == 3 ? 0x20 : 0));
        (void)aux_wr8(DPCD_TRAIN_SET + lane, v);
        /* masque = GENMASK(2,1) swing | GENMASK(6,5) pre-emphasis = 0x66 */
        phy_mask(driving_off[lane], (swing << 1) | (pre << 5), 0x66u);
    }
}

static void train_changemode(void) {
    phy_mask(PHY_SW_RST, 0, 0x1u);
    delay_us(10);
    phy_mask(PHY_SW_RST, 0x1u, 0x1u);
    for (int i = 0; i < 4; i++)
        phy_mask(driving_off[i], 0x11u, 0x77u);  /* EN(bits4,0) + VAL(bits2:1,6:5) à 0 */
    tx_mask(TX_TOP_SWING_EMP, 0, 0x0F0F0F0Fu);
    delay_ms(2);
}

static void train_setting(uint8_t rate, uint8_t lanes) {
    (void)aux_wr8(DPCD_LINK_BW, rate);
    (void)aux_wr8(DPCD_LANE_COUNT, (uint8_t)(lanes | 0x80));
    uint8_t ssc = S.sink_ssc ? BIT(4) : 0;
    (void)aux_wr8(DPCD_SPREAD_AMP, ssc);
    ssc_en(S.sink_ssc);
    /* set_txlane(lanes/2) : séquence override PHY du firmware */
    uint32_t v = lanes / 2;
    tx_mask(ENC4P_3F44, 0x4u, 0x4u);
    tx_mask(ENC4P_3F44, 0x18u, 0x18u);
    for (int t = 0; t < 5; t++) {
        if ((*r32(PHY_BASE, PHY_GLB_STAT02) & 0x1u) == 0x1u) break;
        delay_ms(2);
    }
    tx_mask(ENC4P_3F44, 0, 0x4u);
    if (v == 0) tx_mask(0x35F0, 0, 0xCu); else tx_mask(0x35F0, 0x8u, 0xCu);
    tx_mask(ENC0_CTRL, v & 0x3u, 0x3u);
    tx_mask(0x34A4, v << 2, 0xCu);
    S.linkrate = rate;
    S.lanes = lanes;
    phy_setting();
}

static int lane_cr_done(const uint8_t st[6], uint32_t lane) {
    uint32_t byte = st[lane >> 1];
    uint32_t nib = (byte >> ((lane & 1) * 4)) & 0xF;
    return (nib & 0x1) != 0;
}
static int all_cr_done(const uint8_t st[6]) {
    for (uint32_t l = 0; l < S.lanes; l++) if (!lane_cr_done(st, l)) return 0;
    return 1;
}
static int all_eq_done(const uint8_t st[6]) {
    if ((st[2] & 0x1) == 0) return 0;          /* interlane align */
    for (uint32_t l = 0; l < S.lanes; l++) {
        uint32_t nib = (st[l >> 1] >> ((l & 1) * 4)) & 0xF;
        if ((nib & 0x7) != 0x7) return 0;      /* CR + EQ + symbol locked */
    }
    return 1;
}

enum { TRAIN_OK = 0, TRAIN_FAIL = 1, TRAIN_PLUGOUT = 2 };

static int train_pattern(int tps) {   /* 1..4, <0 = aucun */
    tx_mask(TRANS_3400, 0, 0xF000u);
    if (tps < 0) return 1;
    if (tps == 1) tx_mask(0x3580, 0, 0xF00u);   /* idle pattern off (variante lanes) */
    uint32_t bit = (tps == 1) ? 0x1000u : (tps == 2) ? 0x2000u :
                   (tps == 3) ? 0x4000u : 0x8000u;
    tx_mask(TRANS_3400, bit, 0xF000u);
    uint8_t v = (tps == 1) ? (1 | 0x20) : (tps == 2) ? (2 | 0x20) :
                (tps == 3) ? (3 | 0x20) : 7;
    return aux_wr8(DPCD_TRAIN_PAT, v);
}

static int train_cr(void) {
    (void)train_pattern(1);
    uint32_t prev = 0xFF;
    int voltage_retries = 0;
    for (int attempt = 1; attempt <= 10; attempt++) {
        if (!hpd_high()) { (void)train_pattern(-1); return TRAIN_PLUGOUT; }
        uint8_t adjust[2] = { 0, 0 };
        (void)aux_read(AUX_NATIVE_RD, DPCD_ADJUST_REQ, 2, adjust);
        update_swing_preemph(adjust);
        train_delay_cr();
        uint8_t st[6];
        if (!aux_read(AUX_NATIVE_RD, DPCD_LINK_STATUS, 6, st)) continue;
        if (all_cr_done(st)) return TRAIN_OK;
        if (prev == st[4]) {
            voltage_retries++;
            if (voltage_retries > 5 || ((prev & 0x3) == 3)) break;
        } else voltage_retries = 0;
        prev = st[4];
    }
    (void)aux_wr8(DPCD_TRAIN_PAT, 0);
    (void)train_pattern(-1);
    return TRAIN_FAIL;
}

static int train_eq(void) {
    int tps = S.tps4 ? 4 : S.tps3 ? 3 : 2;
    (void)train_pattern(tps);
    for (int attempt = 1; attempt <= 10; attempt++) {
        if (!hpd_high()) { (void)train_pattern(-1); return TRAIN_PLUGOUT; }
        uint8_t adjust[2] = { 0, 0 };
        (void)aux_read(AUX_NATIVE_RD, DPCD_ADJUST_REQ, 2, adjust);
        update_swing_preemph(adjust);
        train_delay_eq();
        uint8_t st[6];
        if (!aux_read(AUX_NATIVE_RD, DPCD_LINK_STATUS, 6, st)) continue;
        if (all_eq_done(st)) {
            (void)aux_wr8(DPCD_TRAIN_PAT, 0);
            (void)train_pattern(-1);
            return TRAIN_OK;
        }
    }
    (void)aux_wr8(DPCD_TRAIN_PAT, 0);
    (void)train_pattern(-1);
    return TRAIN_FAIL;
}

static uint8_t rate_down(uint8_t r) {
    return r == LINKRATE_HBR3 ? LINKRATE_HBR2 :
           r == LINKRATE_HBR2 ? LINKRATE_HBR :
           r == LINKRATE_HBR ? LINKRATE_RBR : r;
}

static int do_training(void) {
    uint8_t one = 1;
    (void)aux_write(AUX_NATIVE_WR, DPCD_POWER, 1, &one);
    uint8_t sink_count = 0;
    (void)aux_read(AUX_NATIVE_RD, DPCD_LINK_STATUS - 2, 1, &sink_count);
    log_kv("edp_sink_count", sink_count & 0xBF);
    tx_write_byte(TRANS_3404, 0, 0x1u);       /* scramble off pendant l'entraînement */

    uint8_t rate = S.linkrate, lanes = S.lanes;
    for (int limit = 6; limit > 0; limit--) {
        train_changemode();
        train_setting(rate, lanes);
        int ret = train_cr();
        if (ret == TRAIN_PLUGOUT) return -3;
        if (ret != TRAIN_OK) {
            if (rate == LINKRATE_RBR) {
                lanes = (uint8_t)(lanes / 2);
                rate = S.linkrate;
                if (lanes == 0) return -4;
            } else rate = rate_down(rate);
            continue;
        }
        ret = train_eq();
        if (ret == TRAIN_PLUGOUT) return -3;
        if (ret != TRAIN_OK) {
            if (lanes == 4) lanes = 2;
            else if (lanes == 2) lanes = 1;
            else return -4;
            continue;
        }
        S.linkrate = rate;
        S.lanes = lanes;
        tx_write_byte(TRANS_3404, 0x1u, 0x1u);  /* scramble on : flux normal */
        tx_write_byte(ENC0_CTRL, 0x10u, 0x10u); /* enhanced frame mode */
        log_kv("edp_train_rate", rate);
        log_kv("edp_train_lanes", lanes);
        return 0;
    }
    return -4;
}

/* ---------------- MSA / MISC / TU ---------------- */
static void set_msa(void) {
    const struct video_mode *m = &S.mode;
    if (!S.edid_ok) return;   /* repli : registres MSA du snapshot conservés */
    uint32_t hspw = m->hspw, vspw = m->vspw;
    uint32_t hfp = hspw;      /* voir calculs ci-dessous (vs coreboot) */
    uint32_t vfp = vspw;
    uint32_t hbp = (m->hbl >= m->hso + hspw + m->hborder)
                       ? (m->hbl - m->hso - hspw - m->hborder) : 0;
    uint32_t vbp = (m->vbl >= m->vso + vspw + m->vborder)
                       ? (m->vbl - m->vso - vspw - m->vborder) : 0;
    hfp = m->hso >= m->hborder ? (m->hso - m->hborder) : 0;
    vfp = m->vso >= m->vborder ? (m->vso - m->vborder) : 0;
    uint32_t htotal = m->ha + hspw + hbp + hfp;
    uint32_t vtotal = m->va + vspw + vbp + vfp;

    tx_mask(0x3010, htotal & 0xFFFF, 0xFFFF);
    tx_mask(0x3018, (hspw + hbp) & 0xFFFF, 0xFFFF);
    tx_mask(ENC0_3028, hspw & 0x7FFF, 0x7FFF);
    tx_mask(ENC0_3028, 0, 0x8000);
    tx_mask(0x3020, m->ha & 0xFFFF, 0xFFFF);
    tx_mask(0x3014, vtotal & 0xFFFF, 0xFFFF);
    tx_mask(0x301C, (vspw + vbp) & 0xFFFF, 0xFFFF);
    tx_mask(ENC0_302C, vspw & 0x7FFF, 0x7FFF);
    tx_mask(ENC0_302C, 0, 0x8000);
    tx_mask(0x3024, m->va & 0xFFFF, 0xFFFF);
    tx_mask(0x3064, m->ha & 0xFFFF, 0xFFFF);
    tx_mask(0x3154, htotal & 0xFFFF, 0xFFFF);
    tx_mask(0x3158, hfp & 0xFFFF, 0xFFFF);
    tx_mask(0x315C, hspw & 0xFFFF, 0xFFFF);
    tx_mask(0x3160, (hspw + hbp + hfp) & 0xFFFF, 0xFFFF);
    tx_mask(0x3164, m->ha & 0xFFFF, 0xFFFF);
    tx_mask(0x3168, vtotal & 0xFFFF, 0xFFFF);
    tx_mask(0x316C, vfp & 0xFFFF, 0xFFFF);
    tx_mask(0x3170, vspw & 0xFFFF, 0xFFFF);
    tx_mask(0x3174, (vspw + vbp + vfp) & 0xFFFF, 0xFFFF);
    tx_mask(0x3178, m->va & 0xFFFF, 0xFFFF);
}

static void set_video_config(void) {
    tx_write_byte(ENC0_CTRL1 + 1, 0, 0x1u);        /* overwrite MN off */
    set_msa();
    /* MISC : profondeur 8 bits (bit7:5 = 1), format RGB (0) */
    tx_write_byte(ENC0_3034, 0x20u, 0xFEu);
    tx_write_byte(ENC0_3034 + 1, 0x00, 0xFFu);
    tx_write_byte(ENC0_3034, 1u << 5, 0xE0u);
    tx_write_byte(ENC0_MISC1 + 1, 3u, 0x7u);
    tx_mask(ENC0_3034, 0, 0x6u);
    tx_mask(ENC0_3034, 0x8u, 0x8u);
    tx_mask(ENC0_MISC1, 0, 0x7000u);
}

static uint32_t res_is_low(void) {   /* va+vbl <= 525 (seuil du firmware) */
    return (S.mode.va + S.mode.vbl <= 525) ? 1 : 0;
}

static void set_tu(void) {
    uint32_t pixclk_khz = S.mode.pixel_clock_khz;
    int pixclk_mhz = (int)(pixclk_khz / 1000);
    uint32_t bpp = 24;   /* RGB444 8 bits (format fixé dans init) */
    if (S.lanes > 0 && pixclk_khz > 0 && S.linkrate > 0) {
        uint32_t tu = (640u * (uint32_t)pixclk_mhz * bpp) /
                      ((uint32_t)S.linkrate * 27u * S.lanes * 8u);
        log_kv("edp_tu_size", tu);
    }
    uint32_t sram = 8;
    if (S.lanes > 0) {
        sram = S.mode.ha / ((uint32_t)S.lanes * 16u);
        if (sram > 8) sram = 8;
    }
    tx_write_byte(ENC0_MISC1, sram & 0x3F, 0x3F);
    /* settu_setencoder */
    tx_mask(ENC0_MISC1, 0x8000u, 0x8000u);
    tx_mask(ENC0_3040, 0x2020u, 0xFFFFu);
    tx_mask(ENC1_3364, 0x2020u, 0xFFFFu);
    tx_mask(ENC1_3300, 0x2u << 8, 0x3u << 8);
    tx_mask(ENC1_3364, 0x40u << 8, 0x70u << 8);
    /* sdp downcnt init in hblanking */
    uint32_t count_h = 0;
    if (S.lanes == 1) count_h = 0x20;
    else if (S.lanes == 2) count_h = 0x18 + (res_is_low() ? 0x14 : 0);
    else count_h = (pixclk_mhz > (int)S.linkrate * 27) ? 0x8 : (0x10 + (res_is_low() ? 0x08 : 0));
    tx_mask(ENC1_3364, count_h & 0xFFFF, 0xFFFF);
    /* sdp downcnt init */
    uint32_t count = 0;
    if (pixclk_khz > 0)
        count = (sram * 2700u * 8u * S.linkrate) / (pixclk_khz * 4u);
    if (S.lanes == 1) { if (count < 0x1A) count = 0x1A; }
    else if (S.lanes == 2) { uint32_t o = res_is_low() ? 0x04 : 0; if (count < 0x10 + o) count = 0x10 + o; }
    else { if (count < 0x06) count = 0x06; }
    tx_mask(ENC0_3040, count & 0xFFFF, 0xFFFF);
}

/* ---------------- point d'entrée ---------------- */
int cm1406_edp_init_and_train(uint32_t hint_w, uint32_t hint_h) {
    cm1406_uart_puts("edp: snapshot MSA firmware puis réinit TX/PHY/AUX\n");
    /* Snapshot des registres MSA laissés par coreboot (diagnostic :
     * dit si TOP_PWR_STATE=0 conserve les valeurs ; secour si EDID KO) */
    uint32_t snap_htrr = tx_rd(0x3010), snap_vt = tx_rd(0x3014);
    uint32_t snap_ha = tx_rd(0x3020), snap_va = tx_rd(0x3024);
    log_kv("edp_snap_htotal", snap_htrr);
    log_kv("edp_snap_vtotal", snap_vt);
    log_kv("edp_snap_ha", snap_ha & 0xFFFF);
    log_kv("edp_snap_va", snap_va & 0xFFFF);
    log_kv("edp_top_pwr_before", tx_rd(TX_TOP_PWR));
    log_kv("edp_phy_ctrl_before", tx_rd(ENC4P_3F44));

    for (int i = 0; i < 15; i++) S.rx_cap[i] = 0;
    S.dpcd_rev = 0;
    S.linkrate = LINKRATE_HBR2;
    S.lanes = 4;
    S.sink_ssc = 0;
    S.tps3 = 1;
    S.tps4 = 1;
    S.trained = 0;

    /* horloge AUX 26 MHz (CKSYS, comme dptx_power_on du firmware) */
    *r32(CKSYS_BASE, 0x118) = 0xFF000000u;
    *r32(CKSYS_BASE, 0x00C) = 0x20u;
    delay_us(50);

    init_port();
    cm1406_uart_puts("edp: init_port OK\n");

    /* attente HPD (200 ms, comme le firmware) */
    /* Coreboot attend 200 ms max, mais il a ddp_init() entre le rail et
     * ce test ; notre init_port est presque instantané. Le panneau Tarkin
     * peut mettre bien plus que 200 ms à lever HPD après la réalimentation
     * du rail : marge large à 2000 ms (journalisé). */
    uint32_t waited = 0;
    int hpd = 0;
    for (; waited < 2000; waited++) {
        if (hpd_high()) { hpd = 1; break; }
        delay_ms(1);
    }
    log_kv("edp_hpd_high", (uint64_t)hpd);
    log_kv("edp_hpd_wait_ms", waited);
    if (!hpd) {
        cm1406_uart_puts("edp=FAIL HPD jamais haut après rail panneau\n");
        return -2;
    }
    delay_ms(3);   /* WAIT_AUX_READY_TIME_MS */

    check_sinkcap();
    S.edid_ok = read_edid();
    log_kv("edp_edid_ok", (uint64_t)S.edid_ok);
    if (!S.edid_ok) {
        /* Repli explicite : on garde les MSA du snapshot (set_msa
         * sauté) et on estime le pixel clock à 60 fps sur le total
         * snapshot — journalisé, jamais silencieux. */
        S.mode.ha = snap_ha & 0xFFFF;
        S.mode.va = snap_va & 0xFFFF;
        if (S.mode.ha == 0) S.mode.ha = hint_w ? hint_w : 1920;
        if (S.mode.va == 0) S.mode.va = hint_h ? hint_h : 1200;
        S.mode.pixel_clock_khz = (snap_htrr & 0xFFFF) * (snap_vt & 0xFFFF) * 60 / 1000;
        cm1406_uart_puts("edp: EDID illisible — repli snapshot MSA (set_msa sauté)\n");
    } else {
        log_kv("edp_mode_ha", S.mode.ha);
        log_kv("edp_mode_va", S.mode.va);
        log_kv("edp_mode_pixclk_khz", S.mode.pixel_clock_khz);
    }

    int ret = do_training();
    log_kv("edp_train_ret", (uint64_t)(uint32_t)(ret < 0 ? (uint32_t)(-ret) : 0));
    if (ret != 0) {
        cm1406_uart_puts("edp=FAIL link training\n");
        return ret;
    }
    set_video_config();
    S.trained = 1;
    cm1406_uart_puts("edp: entraîné + MSA/MISC programmés (mute encore actif)\n");
    return 0;
}

void cm1406_edp_enable(void) {
    if (!S.trained) {
        cm1406_uart_puts("edp_enable: lien non entraîné, dé-mute quand même tenté\n");
    }
    tx_mask(ENC0_3030, 0, 0x3FFu);   /* bypass MSA off : le MSA programmé part */
    set_tu();
    /* dé-mute vidéo (inverse exact de videomute du firmware) */
    tx_write_byte(ENC0_CTRL, 0x8u, 0xCu);
    tx_write_byte(TX_SECURE11, 0x10u, 0x18u);
    log_kv("edp_enc0_after", tx_rd(ENC0_CTRL));
    log_kv("edp_top_pwr_after", tx_rd(TX_TOP_PWR));
    cm1406_uart_puts("edp: vidéo dé-mutée\n");
}
