# FEASIBILITY — verdict (mis à jour pour la reconstruction 2027)

> **État réel : aucun noyau macOS n'a été exécuté sur CM1406.** Ce dépôt
> contient le payload de sonde, les outils et les pilotes en développement —
> pas un système qui démarre. Les quatre verrous ci-dessous restent les
> questions qui décident du projet ; seuls des journaux matériels les lèvent.

| Question | Réponse | Preuve |
|---|---|---|
| XNU ARM64 peut-il tourner sur ARMv8.2 non-Apple ? | Oui sur Cortex-A76 (Pectin, Pi 5) | projet amont |
| Sur MT8189/firmware d'origine ? | **Non démontré** | V1–V4 ci-dessous |
| Bureau accéléré sur Mali-G57 ? | **Non** : aucun Metal pour Mali | `docs/GRAPHICS.md` |

## Les quatre verrous mesurables

| # | Verrou | Mesure qui tranche | Statut |
|---|---|---|---|
| V1 | EL2 au handoff depthcharge | `current_el` journalisé par stage0 | `[INCONNU]` — stage0 prêt à mesurer |
| V2 | GICv3 exploitable par XNU | `gicd_ctr` + livraison d'IRQ sous stage0/shim | `[INCONNU]` |
| V3 | DMA pages 16 Kio vs SMI 4 Kio MediaTek | test de transfert eMMC/USB | `[INCONNU]` |
| V4 | Chemin d'image sans Metal | comportement WindowServer sans device | `[INCONNU]`, GPU `BLOCKED` |

## Incompatibilités structurelles [DÉMONTRÉ]

1. Pas de Secure Enclave → Apple Pay/FairPlay/attestation : `NOT POSSIBLE`.
2. Pas d'UEFI → payload depthcharge (pas de chargeur UEFI type N1X).
3. Pas de Metal Mali → pas d'accélération ; framebuffer linéaire seulement.
4. Pas de TRM MediaTek public → registres via noyau ChromeOS (GPL, cité).

## Ce que la reconstruction apporte par rapport à l'ancien dépôt

Les DTS amont Tarkin lus en entier lèvent les anciennes inconnues
d'inventaire : codec **RT5650** confirmé, USB **x5** cartographié avec le
hub interne, **PCIe/MT7925** confirmé, eDP **4 voies HBR2**, HDMI via
**IT61620**, clavier **CM1406 18 colonnes** (variantes US/CA), variantes
tactile/pavé par overlay. Tout est épinglé dans
`macos/cm1406/include/cm1406_regs.h` et `hardware/compatibility.json`.
