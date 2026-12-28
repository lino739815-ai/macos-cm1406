/* stage0 — installer shell screen (J1). See ui.h.
 *
 * The framebuffer, when depthcharge describes one (simplefb node in the FDT),
 * is drawn to directly: this payload runs with the MMU off (boot protocol), so
 * plain stores reach the scanout memory. Format strings follow simplefb
 * conventions ("x8r8g8b8", "a8b8g8r8", ...): channel letters in memory order.
 *
 * Status: DEVELOPMENT shell. Untested on Tarkin: whether depthcharge actually
 * passes a simplefb node for this board is [THÉORIQUE] until measured — which
 * is why the same text also lands in the journal (ui_* keys via log.h).
 */

#include "ui.h"

#include "log.h"

/* --------------------------------------------------------------------- text */

static const char *const UI_TITLE = "INSTALLER CM1406";
static const char *const UI_SUBTITLE = "SHELL D INTERFACE - JALON J1";
static const char *const UI_MENU[5] = {
    "1. INSTALLER MACOS",
    "2. UTILITAIRE DE DISQUE",
    "3. TERMINAL",
    "4. DIAGNOSTICS J1",
    "5. REDEMARRER",
};
static const char *const UI_BODY[9] = {
    "CET ECRAN EST UN SHELL",
    "D INTERFACE POUR LE JALON J1.",
    "",
    "LES FONCTIONS D INSTALLATION",
    "NE SONT PAS ENCORE",
    "IMPLEMENTEES.",
    "",
    "AUCUNE ECRITURE N A ETE FAITE",
    "SUR LE DISQUE INTERNE.",
};
static const char *const UI_BOTTOM =
    "CIBLE: EMMC INTERNE (AUCUNE ECRITURE) - STAGE0 J1";

static void log_indexed(const char *prefix, uint32_t index, const char *value)
{
    char key[16];
    uint32_t n = 0;
    while (prefix[n] && n < sizeof(key) - 3u) {
        key[n] = prefix[n];
        ++n;
    }
    key[n++] = (char)('0' + (index % 10u));
    key[n] = '\0';
    log_kv_str(key, value);
}

void ui_log_lines(void)
{
    log_kv_str("ui_screen", "installer-shell-j1");
    log_kv_str("ui_title", UI_TITLE);
    for (uint32_t i = 0; i < 5u; ++i)
        log_indexed("ui_menu_", i + 1u, UI_MENU[i]);
    for (uint32_t i = 0; i < 9u; ++i)
        log_indexed("ui_body_", i + 1u, UI_BODY[i]);
    log_kv_str("ui_bottom", UI_BOTTOM);
}

/* ----------------------------------------------------------------- 5x7 font */
/* Five pixels wide, seven tall; one byte per row, bit 4 = leftmost pixel.
 * Uppercase only (lowercase folds to uppercase); unknown glyphs are blank. */

struct glyph {
    char c;
    uint8_t rows[7];
};

static const struct glyph FONT[] = {
    {'A', {0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11}},
    {'B', {0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E}},
    {'C', {0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E}},
    {'D', {0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C}},
    {'E', {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F}},
    {'F', {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10}},
    {'G', {0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F}},
    {'H', {0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11}},
    {'I', {0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E}},
    {'J', {0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C}},
    {'K', {0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11}},
    {'L', {0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F}},
    {'M', {0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11}},
    {'N', {0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11}},
    {'O', {0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E}},
    {'P', {0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10}},
    {'Q', {0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D}},
    {'R', {0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11}},
    {'S', {0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E}},
    {'T', {0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04}},
    {'U', {0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E}},
    {'V', {0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04}},
    {'W', {0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11}},
    {'X', {0x11, 0x0A, 0x04, 0x04, 0x04, 0x0A, 0x11}},
    {'Y', {0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04}},
    {'Z', {0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F}},
    {'0', {0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E}},
    {'1', {0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E}},
    {'2', {0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F}},
    {'3', {0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E}},
    {'4', {0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02}},
    {'5', {0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E}},
    {'6', {0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E}},
    {'7', {0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08}},
    {'8', {0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E}},
    {'9', {0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C}},
    {' ', {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00}},
    {'.', {0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C}},
    {',', {0x00, 0x00, 0x00, 0x00, 0x0C, 0x08, 0x10}},
    {':', {0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x0C, 0x00}},
    {'-', {0x00, 0x00, 0x00, 0x0E, 0x00, 0x00, 0x00}},
    {'_', {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1F}},
    {'/', {0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10}},
    {'(', {0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02}},
    {')', {0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08}},
    {'+', {0x00, 0x04, 0x04, 0x0E, 0x04, 0x04, 0x00}},
    {'>', {0x08, 0x04, 0x02, 0x01, 0x02, 0x04, 0x08}},
    {'<', {0x02, 0x04, 0x08, 0x10, 0x08, 0x04, 0x02}},
    {'=', {0x00, 0x00, 0x1F, 0x00, 0x1F, 0x00, 0x00}},
    {'!', {0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04}},
    {'?', {0x0E, 0x11, 0x01, 0x06, 0x04, 0x00, 0x04}},
    {'\'', {0x04, 0x04, 0x08, 0x00, 0x00, 0x00, 0x00}},
    {'"', {0x0A, 0x0A, 0x0A, 0x00, 0x00, 0x00, 0x00}},
    {'#', {0x0A, 0x0A, 0x1F, 0x0A, 0x1F, 0x0A, 0x0A}},
    {'%', {0x19, 0x1A, 0x02, 0x04, 0x08, 0x16, 0x13}},
    {'*', {0x04, 0x15, 0x04, 0x1F, 0x04, 0x15, 0x04}},
    {';', {0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x08, 0x10}},
    {'[', {0x0E, 0x08, 0x08, 0x08, 0x08, 0x08, 0x0E}},
    {']', {0x0E, 0x02, 0x02, 0x02, 0x02, 0x02, 0x0E}},
};

static const uint8_t BLANK_GLYPH[7] = {0, 0, 0, 0, 0, 0, 0};

static const uint8_t *glyph_for(char c)
{
    if (c >= 'a' && c <= 'z')
        c = (char)(c - 'a' + 'A');
    for (uint32_t i = 0; i < sizeof(FONT) / sizeof(FONT[0]); ++i) {
        if (FONT[i].c == c)
            return FONT[i].rows;
    }
    return BLANK_GLYPH;
}

/* ------------------------------------------------------------------ drawing */

struct rgb {
    uint8_t r, g, b;
};

static const struct rgb COL_BG = {18, 22, 30};
static const struct rgb COL_PANEL = {34, 40, 54};
static const struct rgb COL_BORDER = {96, 108, 130};
static const struct rgb COL_TEXT = {228, 233, 242};
static const struct rgb COL_DIM = {156, 166, 184};
static const struct rgb COL_AMBER = {235, 165, 55};
static const struct rgb COL_DARK = {26, 20, 8};

struct fbview {
    volatile uint8_t *base;
    uint32_t w, h, stride;
    char ch[4]; /* channel letter per byte, in memory order */
};

static int fbview_init(struct fbview *v, const struct fdt_framebuffer *fb)
{
    if (!fb->has_reg || !fb->has_size)
        return 0;
    if (fb->width < 64u || fb->width > 16384u || fb->height < 64u ||
        fb->height > 16384u)
        return 0;
    if (fb->stride < fb->width * 4u)
        return 0;
    if ((uint64_t)fb->stride * fb->height > fb->reg_size)
        return 0;
    if (fb->reg_size > (512ull << 20))
        return 0;
    /* format like "x8r8g8b8": letter,digit alternating, four channels */
    for (uint32_t i = 0; i < 4u; ++i) {
        char c = fb->format[2u * i];
        if (c != 'r' && c != 'g' && c != 'b' && c != 'a' && c != 'x')
            return 0;
        if (fb->format[2u * i + 1u] < '0' || fb->format[2u * i + 1u] > '9')
            return 0;
        v->ch[i] = c;
    }
    v->base = (volatile uint8_t *)(uintptr_t)fb->reg_base;
    v->w = fb->width;
    v->h = fb->height;
    v->stride = fb->stride;
    return 1;
}

static void put_pixel(const struct fbview *v, int32_t x, int32_t y,
                      struct rgb col)
{
    volatile uint8_t *p;
    if (x < 0 || y < 0 || (uint32_t)x >= v->w || (uint32_t)y >= v->h)
        return;
    p = v->base + (uint32_t)y * v->stride + (uint32_t)x * 4u;
    for (uint32_t i = 0; i < 4u; ++i) {
        switch (v->ch[i]) {
        case 'r':
            p[i] = col.r;
            break;
        case 'g':
            p[i] = col.g;
            break;
        case 'b':
            p[i] = col.b;
            break;
        default: /* 'a' / 'x': opaque */
            p[i] = 0xFF;
            break;
        }
    }
}

static void fill_rect(const struct fbview *v, int32_t x, int32_t y,
                      int32_t w, int32_t h, struct rgb col)
{
    int32_t x0 = x < 0 ? 0 : x;
    int32_t y0 = y < 0 ? 0 : y;
    int32_t x1 = x + w;
    int32_t y1 = y + h;
    if (x1 > (int32_t)v->w)
        x1 = (int32_t)v->w;
    if (y1 > (int32_t)v->h)
        y1 = (int32_t)v->h;
    for (int32_t yy = y0; yy < y1; ++yy) {
        for (int32_t xx = x0; xx < x1; ++xx)
            put_pixel(v, xx, yy, col);
    }
}

static uint32_t text_px(const char *s, uint32_t scale)
{
    uint32_t n = 0;
    while (s[n])
        ++n;
    if (n == 0)
        return 0;
    return n * 6u * scale - scale;
}

/* Draw text, clipped to [.., max_x) x [.., max_y). */
static void draw_text(const struct fbview *v, int32_t x, int32_t y,
                      uint32_t scale, struct rgb col, const char *text,
                      int32_t max_x, int32_t max_y)
{
    int32_t cx = x;
    for (const char *p = text; *p; ++p) {
        const uint8_t *g = glyph_for(*p);
        if (cx + (int32_t)(5u * scale) > max_x)
            break;
        if (y + (int32_t)(7u * scale) > max_y)
            break;
        for (uint32_t row = 0; row < 7u; ++row) {
            for (uint32_t bit = 0; bit < 5u; ++bit) {
                if (g[row] & (uint8_t)(0x10u >> bit)) {
                    fill_rect(v, cx + (int32_t)(bit * scale),
                              y + (int32_t)(row * scale),
                              (int32_t)scale, (int32_t)scale, col);
                }
            }
        }
        cx += (int32_t)(6u * scale);
    }
}

static void draw_panel(const struct fbview *v, int32_t x, int32_t y,
                       int32_t w, int32_t h, uint32_t thick)
{
    fill_rect(v, x, y, w, h, COL_PANEL);
    fill_rect(v, x, y, w, (int32_t)thick, COL_BORDER);
    fill_rect(v, x, y + h - (int32_t)thick, w, (int32_t)thick, COL_BORDER);
    fill_rect(v, x, y, (int32_t)thick, h, COL_BORDER);
    fill_rect(v, x + w - (int32_t)thick, y, (int32_t)thick, h, COL_BORDER);
}

/* --------------------------------------------------------------------- draw */

int ui_draw(const struct fdt_framebuffer *fb)
{
    struct fbview v;
    uint32_t S, margin, bar_h, bot_h;
    int32_t w, h;

    if (!fbview_init(&v, fb))
        return 0;
    w = (int32_t)v.w;
    h = (int32_t)v.h;

    S = v.w / 540u;
    if (S == 0)
        S = 1;
    if (S > 4u)
        S = 4u;
    if (v.h < 240u)
        S = 1;

    margin = 6u * S;
    bar_h = 17u * S;
    bot_h = 11u * S;

    fill_rect(&v, 0, 0, w, h, COL_BG);

    /* Title bar */
    fill_rect(&v, 0, 0, w, (int32_t)bar_h, COL_PANEL);
    fill_rect(&v, 0, (int32_t)bar_h, w, (int32_t)S, COL_AMBER);
    draw_text(&v, (int32_t)margin, (int32_t)(4u * S), S, COL_TEXT, UI_TITLE,
              w, (int32_t)bar_h);
    {
        uint32_t subw = text_px(UI_SUBTITLE, S);
        int32_t subx = w - (int32_t)margin - (int32_t)subw;
        int32_t title_end =
            (int32_t)margin + (int32_t)text_px(UI_TITLE, S) + (int32_t)(6u * S);
        if (subx > title_end)
            draw_text(&v, subx, (int32_t)(6u * S), S, COL_DIM, UI_SUBTITLE, w,
                      (int32_t)bar_h);
    }

    /* Bottom bar */
    fill_rect(&v, 0, h - (int32_t)bot_h, w, (int32_t)bot_h, COL_PANEL);
    fill_rect(&v, 0, h - (int32_t)bot_h - (int32_t)S, w, (int32_t)S, COL_AMBER);
    draw_text(&v, (int32_t)margin, h - (int32_t)bot_h + (int32_t)(2u * S), S,
              COL_TEXT, UI_BOTTOM, w, h);

    /* Too small for the two-pane layout: title + bottom only. */
    if (h < (int32_t)(bar_h + bot_h + 34u * S)) {
        draw_text(&v, (int32_t)margin,
                  (int32_t)bar_h + (int32_t)(10u * S), S, COL_DIM,
                  "SHELL D INTERFACE - DEMO", w, h - (int32_t)bot_h);
        return 1;
    }

    {
        int32_t content_y = (int32_t)bar_h + (int32_t)(5u * S);
        int32_t content_h =
            h - content_y - (int32_t)bot_h - (int32_t)(5u * S);
        int32_t left_w = (w - (int32_t)(3u * margin)) * 2 / 5;
        int32_t right_x = (int32_t)margin + left_w + (int32_t)margin;
        int32_t right_w = w - right_x - (int32_t)margin;
        uint32_t thick = S >= 2u ? 2u : 1u;

        /* Left pane: step menu, first entry selected (stub). */
        draw_panel(&v, (int32_t)margin, content_y, left_w, content_h, thick);
        draw_text(&v, (int32_t)margin + (int32_t)(3u * S),
                  content_y + (int32_t)(3u * S), S, COL_DIM,
                  "ETAPES DE L INSTALLATION",
                  (int32_t)margin + left_w - (int32_t)(2u * S),
                  content_y + content_h);
        for (uint32_t i = 0; i < 5u; ++i) {
            int32_t iy = content_y + (int32_t)(8u * S) +
                         (int32_t)(i * 11u * S);
            if (i == 0) {
                fill_rect(&v, (int32_t)margin + (int32_t)(2u * S),
                          iy - (int32_t)S, left_w - (int32_t)(4u * S),
                          (int32_t)(9u * S), COL_AMBER);
                draw_text(&v, (int32_t)margin + (int32_t)(4u * S), iy, S,
                          COL_DARK, "> 1. INSTALLER MACOS",
                          (int32_t)margin + left_w - (int32_t)(2u * S),
                          content_y + content_h);
            } else {
                draw_text(&v, (int32_t)margin + (int32_t)(4u * S), iy, S,
                          COL_TEXT, UI_MENU[i],
                          (int32_t)margin + left_w - (int32_t)(2u * S),
                          content_y + content_h);
            }
        }

        /* Right pane: description of the (stub) install function. */
        draw_panel(&v, right_x, content_y, right_w, content_h, thick);
        draw_text(&v, right_x + (int32_t)(3u * S),
                  content_y + (int32_t)(3u * S), S, COL_TEXT,
                  "INSTALLATION DE MACOS",
                  right_x + right_w - (int32_t)(2u * S),
                  content_y + content_h);
        for (uint32_t i = 0; i < 9u; ++i) {
            draw_text(&v, right_x + (int32_t)(3u * S),
                      content_y + (int32_t)(9u * S) +
                          (int32_t)(i * 10u * S),
                      S, COL_DIM, UI_BODY[i],
                      right_x + right_w - (int32_t)(2u * S),
                      content_y + content_h);
        }
    }
    return 1;
}
