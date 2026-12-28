/* stage0 — J1 installer shell screen.
 *
 * Draws a macOS-installer-style shell (title bar, step menu, description pane,
 * status bar) on the simplefb framebuffer depthcharge may describe in the
 * device tree — when it does not, the same text is still mirrored into the
 * MMAC1 journal (ui_* keys) by ui_log_lines(). Every entry is a stub: no
 * function behind the interface is implemented yet, and nothing is written
 * to any storage. See ui.c.
 */
#pragma once

#include "fdt_min.h"

/* Log the shell's text lines as ui_screen / ui_title / ui_menu_N / ui_body_N. */
void ui_log_lines(void);

/* Draw the shell on fb. Returns 1 if drawn, 0 if fb is unusable/absent. */
int ui_draw(const struct fdt_framebuffer *fb);
