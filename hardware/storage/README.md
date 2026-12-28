# hardware/storage — eMMC interne et stockage USB

**Statut : `RESEARCH`.**

## eMMC

| Élément | Valeur | Confiance |
|---|---|---|
| Type | eMMC 5.1, `mmcblk0`, 64/128/256 Go | déclaré + `DÉMONTRÉ` (SoC) |
| Contrôleur | MediaTek **MSDC** | `THÉORIQUE` |
| Pilote Linux | `drivers/mmc/host/mtk-sd.c` | `DÉMONTRÉ` |
| Pilote macOS | **aucun** — macOS n'a pas de pilote eMMC hôte générique | `DÉMONTRÉ` |

### Pourquoi ce n'est pas la priorité

Pectin démarre depuis **USB** (SSD ou clé) et traite le NVMe/eMMC ensuite. Ici :

1. la machine démarre déjà depuis USB en mode développeur ;
2. un volume APFS sur USB suffit à un premier `launchd` ;
3. l'eMMC exige un pilote `IOBlockStorageDevice` neuf **et** une analyse DMA (verrou V3).

⇒ **Recommandation : USB d'abord, eMMC plus tard, ou jamais.**

## USB (stockage amovible)

| Élément | Valeur | Confiance |
|---|---|---|
| Contrôleurs | xHCI MediaTek (+ DWC3 pour le dual-role) | `THÉORIQUE` |
| Réutilisation possible | pont `AppleUSBXHCIPCI` de Pectin (`docs/apple-usb.md`) | `NON VERIFIE` |
| Risque | pages de 16 Kio côté XNU vs granularité DMA | `INCONNU` |

## Prochaine mesure

Nœuds `mmc`/`usb` du DT (`tools/device-tree/dts_scan.py`), puis `lsblk` et `dmesg` sous
ChromeOS (`tools/hardware-info/collect.sh`).
