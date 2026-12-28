# hardware/mediatek — SoC, interruptions, horloges, énergie

**Statut : `RESEARCH`.**

## Ce qui est su

| Élément | Valeur | Confiance |
|---|---|---|
| SoC | MediaTek MT8189 (Kompanio 540), 6 nm | `DÉMONTRÉ` (fiche) |
| CPU | 2× Cortex-A78 + 6× Cortex-A55, ARMv8.2-A | `DÉMONTRÉ` |
| Carte | `google,tarkin` (famille Skywalker) | `DÉMONTRÉ` |
| Boot | coreboot → TF-A BL31 → depthcharge | `DÉMONTRÉ` (doc TF-A) |
| IRQ | GICv3 + `sysirq` (famille MediaTek) | `THÉORIQUE` pour MT8189 précisément |

## Ce qui est inconnu, et comment le lever

| Inconnue | Mesure |
|---|---|
| version exacte du GIC sur Tarkin | nœud `interrupt-controller` du DT (`tools/device-tree/dts_scan.py`) |
| granules de page supportés | `ID_AA64MMFR0_EL1` via stage0 |
| PAC / FlagM / LSE2 présents ? | `ID_AA64ISAR0/1_EL1` via stage0 |
| arbre d'horloges réel | `clk-mt8189.c` (ChromeOS) + nœuds `clock` du DT |
| domaines d'alimentation | `SCPSYS` (ChromeOS) |
| IOMMU/SMI et granularité DMA | pilotes ChromeOS + mesure (verrou V3) |

## Pourquoi c'est le point dur du projet

Sans TRM, tout repose sur la lecture du noyau ChromeOS (GPL-2.0) : citer les fichiers,
jamais copier le code (ce dépôt est MIT). Voir `docs/HARDWARE.md` §4.
