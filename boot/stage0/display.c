/* SPDX-License-Identifier: MIT */
/* Restauration de l'écran eDP après le handoff depthcharge.
 *
 * Contexte (sources depthcharge, board Skywalker MT8189) : coreboot
 * initialise tout l'affichage (clocks MMSYS, pipeline OVL/RDMA/mutex,
 * entraînement du lien eDP, panneau) et laisse un framebuffer linéaire
 * physique. depthcharge ne fait qu'armer OVL0 sur ce FB pour son UI.
 * Au handoff vers le payload, depthcharge éteint l'écran
 * (display_cleanup CleanupOnHandoff -> display_stop) :
 *   - backlight_update(false) : GPIO BL_EN + PWM à 0
 *   - mtk_display_stop        : OVL_EN=0, OVL0_2L_EN=0
 *   - panel_poweroff (BOE)    : eDP muet, TOP_PWR_STATE=0, rail
 *                               pp3300_edp coupé après 120 ms
 * Résultat observé sur matériel : écran noir au démarrage du payload.
 *
 * Cette restauration rejoue l'inverse, dans l'ordre sûr :
 * rail 3.3V panneau -> réinit TX + link training eDP (edp.c) ->
 * motif dans le FB -> OVL armé -> dé-mute vidéo ->
 * backlight. L'adresse du FB est relue dans OVL_L0_ADDR : depthcharge
 * n'efface pas ce registre à l'arrêt, il contient toujours l'adresse
 * physique du framebuffer coreboot.
 *
 * Faits matériels (aucun code GPL recopié, implémentation originale) :
 *  - OVL0 0x14002000, DISP_REG_OVL_EN 0x0C, OVL_L0_ADDR 0xF40,
 *    OVL0_2L_EN 0x100C : depthcharge drivers/video/mtk_ddp.c,
 *    board/skywalker/board.c (new_mtk_display(ovl=0x14002000, lanes=2)).
 *  - eDP TX 0x11B70000, APB_WSTRB 0x2010=0x11 pour écrire les registres
 *    sécurisés, ENC0_CTRL 0x3000 bits[3:2] mute, SECURE_REG11 0x402C
 *    bits[4:3] mute, TOP_PWR_STATE 0x2000 : depthcharge
 *    drivers/video/mtk_edp.c (séquence d'arrêt inversée).
 *  - Rail pp3300_edp = GPIO25, backlight enable = GPIO13,
 *    PWM control = pad DISP_PWM0 = GPIO29 : DTS Tarkin
 *    (mt8189-skywalker.dtsi pp3300_edp_x/backlight) et coreboot
 *    skywalker baseboard/gpio.h (GPIO_EN_PP3300_EDP_X=DSI_LCM_RST=25,
 *    GPIO_EDP_BL_EN_1V8=13, GPIO_BL_PWM_1V8=DISP_PWM0=29).
 *  - Pinctrl MT8189 base 0x10005000, groupes de 32 pins :
 *    DIR@0x000, DOUT@0x100, DIN@0x200, MODE@0x300, chaque groupe
 *    {VAL,SET,RST,ALIGN} : depthcharge drivers/gpio/mt8189.h.
 *    Coreboot a déjà réglé MODE/DIR de ces pads en sorties GPIO :
 *    on ne touche que DOUT, comme depthcharge.
 *  - Défaut de luminosité : GPIO PWM à 1 = plein éclat (le firmware
 *    ne fait que on/off ; le PWM réel disp_pwm0 est pour plus tard).
 */
#include "display.h"
#include "uart.h"
#include "edp.h"

#define OVL0_BASE        0x14002000u
#define OVL_EN           0x000Cu
#define OVL_L0_SRC_SIZE  0x0F38u
#define OVL_L0_ADDR      0x0F40u
#define OVL_L0_PITCH     0x0F44u
#define OVL0_2L_EN       0x100Cu

/* Le TX eDP est entièrement géré par edp.c (réinit + training). */

#define GPIO_BASE        0x10005000u
#define GPIO_DOUT        0x100u        /* + groupe*16, SET +4, RST +8 */
#define PAD_PP3300_EDP   25u
#define PAD_BL_EN        13u
#define PAD_BL_PWM       29u

#define DRAM_BASE        0x40000000ull
#define DRAM_LIMIT       0x240000000ull   /* DRAM + 32 Gio, garde large */

static volatile uint32_t *reg32(uint32_t base, uint32_t off) {
    return (volatile uint32_t *)(uintptr_t)(base + off);
}

static void gpio_out(uint32_t pad, int level) {
    uint32_t group = pad / 32;
    uint32_t bit = 1u << (pad % 32);
    volatile uint32_t *dout = reg32(GPIO_BASE, GPIO_DOUT + group * 16);
    dout[level ? 1 : 2] = bit;         /* SET=idx1, RST=idx2 */
}

static void delay_ms(uint32_t ms) {
    uint64_t freq, start, now;
    __asm__ volatile("mrs %0, CNTFRQ_EL0" : "=r"(freq));
    if (freq == 0) return;
    __asm__ volatile("mrs %0, CNTPCT_EL0" : "=r"(start));
    uint64_t ticks = (freq / 1000) * ms;
    do {
        __asm__ volatile("mrs %0, CNTPCT_EL0" : "=r"(now));
    } while (now - start < ticks);
}

static void log_kv(const char *key, uint64_t v) {
    cm1406_uart_puts(key);
    cm1406_uart_puts("=0x");
    cm1406_uart_hex64(v);
    cm1406_uart_puts("\n");
}

/* Diagnostic visible sans adaptateur série : en cas d'échec, le
 * backlight clignote un code d'étape (l'utilisateur compte). Répété
 * 6 fois puis laissé allumé ; le retour permet ensuite le WFI de
 * sonde (ou le saut XNU) sans masquer le verdict UART. */
static void backlight_blink_code(int code) {
    for (int rep = 0; rep < 6; rep++) {
        for (int i = 0; i < code; i++) {
            gpio_out(PAD_BL_EN, 1);
            gpio_out(PAD_BL_PWM, 1);
            delay_ms(700);
            gpio_out(PAD_BL_EN, 0);
            gpio_out(PAD_BL_PWM, 0);
            delay_ms(500);
        }
        delay_ms(1600);
    }
    gpio_out(PAD_BL_EN, 1);
    gpio_out(PAD_BL_PWM, 1);
}

int cm1406_display_restore(void) {
    static int done;
    if (done) return 0;
    done = 1;

    cm1406_uart_puts("display: restauration écran (inverse de display_stop depthcharge)\n");

    /* 1. Adresse du FB laissée dans OVL_L0_ADDR par coreboot/depthcharge. */
    uint32_t fb = *reg32(OVL0_BASE, OVL_L0_ADDR);
    uint32_t src_size = *reg32(OVL0_BASE, OVL_L0_SRC_SIZE);
    uint32_t pitch_raw = *reg32(OVL0_BASE, OVL_L0_PITCH);
    log_kv("display_fb_addr", fb);
    log_kv("display_ovl_src_size_raw", src_size);
    log_kv("display_ovl_pitch_raw", pitch_raw);
    log_kv("display_ovl_en_before", *reg32(OVL0_BASE, OVL_EN));
    int fb_valid = !(fb == 0 || (fb & 0xFFFu) != 0 ||
                     (uint64_t)fb < DRAM_BASE || (uint64_t)fb >= DRAM_LIMIT);
    if (!fb_valid)
        cm1406_uart_puts("display=FB_INVALIDE (OVL_L0_ADDR invraisemblable, on tente quand même le lien)\n");

    /* 2. Taille à remplir : pitch*hauteur si cohérents, sinon défaut 1080p/1200p. */
    uint32_t a = src_size & 0xFFFFu, b = (src_size >> 16) & 0xFFFFu;
    uint32_t w = 1920, h = 1200, stride = 1920 * 4;
    if (a >= 640 && a <= 3840 && b >= 480 && b <= 2160) {
        /* deux lectures possibles (w,h) ou (h,w) : le pitch tranche */
        if (pitch_raw >= a * 4 && pitch_raw <= a * 4 + 4096) { w = a; h = b; stride = pitch_raw; }
        else if (pitch_raw >= b * 4 && pitch_raw <= b * 4 + 4096) { w = b; h = a; stride = pitch_raw; }
        else { w = a; h = b; stride = a * 4; }
    }
    uint64_t fb_bytes = (uint64_t)stride * h;
    if (fb_bytes > 64ull * 1024 * 1024) fb_bytes = 64ull * 1024 * 1024;
    log_kv("display_w", w);
    log_kv("display_h", h);
    log_kv("display_stride", stride);
    log_kv("display_fb_bytes", fb_bytes);

    /* 3. Rail panneau 3.3V puis stabilisation. */
    gpio_out(PAD_PP3300_EDP, 1);
    delay_ms(120);

    /* 4. Réinit TX/PHY/AUX + EDID + link training (edp.c). Un simple
     * dé-mute + TOP_PWR=1 (correctif PR #41) ne suffit pas : la coupure
     * TOP_PWR_STATE=0 + rail panneau perd l'état du lien, et le panneau
     * réalimenté exige un réentraînement. Retour terrain : toujours noir
     * avec le seul dé-mute. */
    int edp_ret = cm1406_edp_init_and_train(w, h);
    log_kv("display_edp_ret", (uint64_t)(uint32_t)edp_ret);
    if (edp_ret != 0) {
        /* Un panneau fraîchement réalimenté peut exiger un cycle complet
         * du rail (veille interne du Tcon) avant d'accepter l'entraînement. */
        cm1406_uart_puts("display: retry avec cycle rail panneau\n");
        gpio_out(PAD_PP3300_EDP, 0);
        delay_ms(300);
        gpio_out(PAD_PP3300_EDP, 1);
        delay_ms(300);
        edp_ret = cm1406_edp_init_and_train(w, h);
        log_kv("display_edp_ret2", (uint64_t)(uint32_t)edp_ret);
    }

    /* 5. Motif de test (bandes de couleur, indépendant de la résolution). */
    static const uint32_t colors[4] = { 0x00FFFFFFu, 0x00FF0000u, 0x0000FF00u, 0x000000FFu };
    volatile uint32_t *px = (volatile uint32_t *)(uintptr_t)fb;
    uint64_t npix = fb_valid ? fb_bytes / 4 : 0;
    for (uint64_t i = 0; i < npix; i++) {
        uint64_t band = (i / 64) % 4;
        uint64_t grad = (i / 256) & 0x3F;
        px[i] = colors[band] & (0x00FEFEFEu - (grad << 1));
    }
    __asm__ volatile("dsb sy" ::: "memory");

    /* 6. Réarmement OVL0 (adresse inchangée, 2L + EN comme au boot firmware). */
    if (fb_valid) {
        *reg32(OVL0_BASE, OVL_L0_ADDR) = fb;
        *reg32(OVL0_BASE, OVL0_2L_EN) |= 1u;
        *reg32(OVL0_BASE, OVL_EN) = 1;
    }
    log_kv("display_ovl_en_after", *reg32(OVL0_BASE, OVL_EN));

    /* 6b. Dé-mute vidéo TX (TU + unmute), après l'armement OVL —
     * même enchaînement que le firmware (enable après rendu). */
    cm1406_edp_enable();

    /* 7. Backlight : enable puis PWM (pleine luminosité, comme le firmware). */
    gpio_out(PAD_BL_EN, 1);
    gpio_out(PAD_BL_PWM, 1);
    delay_ms(10);

    if (fb_valid && edp_ret == 0) {
        cm1406_uart_puts("display=RESTAURÉ (motif visible si le lien eDP a repris)\n");
        return 0;
    }

    /* Échec : code clignotant du backlight (cf. backlight_blink_code).
     *   2 = HPD jamais haut (rail/panneau)    3 = panneau parti en training
     *   4 = link training KO                  5 = adresse FB invalide
     *   6 = autre échec eDP                   */
    int code = !fb_valid ? 5 : (edp_ret == -2 ? 2 : edp_ret == -3 ? 3 : edp_ret == -4 ? 4 : 6);
    log_kv("display_fail_code", (uint64_t)code);
    cm1406_uart_puts("display=ÉCHEC (voir clignotements backlight)\n");
    backlight_blink_code(code);
    return -code;
}
