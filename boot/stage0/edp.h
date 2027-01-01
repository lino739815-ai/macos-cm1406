/* SPDX-License-Identifier: MIT */
/* Réinitialisation du TX eDP MT8189 après le handoff depthcharge
 * (voir edp.c). Appelé par display.c entre l'allumage du rail panneau
 * et l'armement d'OVL. */
#pragma once
#include <stdint.h>

/* Remonte le rail est déjà fait par l'appelant. Initialise le TX
 * (registres init/digital/phy/aux), attend HPD, lit les capacités
 * DPCD du panneau, lit son EDID via AUX, entraîne le lien
 * (clock recovery + channel EQ, avec repli débit/lanes), programme
 * MSA/MISC/couleur. hint_w/h = taille lue dans OVL (secours si EDID
 * illisible). Retourne 0 si le lien est entraîné, <0 sinon (chaque
 * étape est journalisée sur UART0). */
int cm1406_edp_init_and_train(uint32_t hint_w, uint32_t hint_h);

/* Étape finale façon firmware : TU + désactivation du mute vidéo.
 * À appeler après l'armement OVL (le flux vidéo part ensuite). */
void cm1406_edp_enable(void);
