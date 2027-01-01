/* SPDX-License-Identifier: MIT */
/* Restauration d'écran après handoff depthcharge (voir display.c). */
#pragma once
int cm1406_display_restore(void);   /* 0 = OK, <0 = échec (code clignotant) */
