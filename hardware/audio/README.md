# hardware/audio — codec, I²S, routage

**Statut : `NOT STARTED`.**

## Ce qui est connu… et ce qui ne l'est pas

| Élément | Valeur | Confiance |
|---|---|---|
| Codec | **non identifié** ; la référence `mt8189_rt5650` apparaît dans des rapports communautaires | `INCONNU` (non vérifié) |
| Liaison | I²S / DSP audio MediaTek | `THÉORIQUE` |
| Pilote Linux | `sound/soc/mediatek/mt8189*` (arbre ChromeOS, à confirmer) | `INCONNU` |
| Pilote macOS | aucun | `DÉMONTRÉ` |

## Pourquoi `NOT STARTED` et non `RESEARCH`

On ne sait même pas **quel** codec est soudé. Écrire une note d'ingénierie sur un composant
non identifié serait de la spéculation déguisée.

## Prochaine mesure (ChromeOS, lecture seule)

```sh
cat /proc/asound/cards
cat /proc/asound/pcm
ls /sys/bus/i2c/devices/          # un codec est souvent un périphérique I²C
dmesg | grep -i -E 'codec|rt5650|max98|i2s'
```

Puis lire les nœuds audio du DT Tarkin avec `tools/device-tree/dts_scan.py`.

## Rappel

Pectin a écrit un pilote audio HDMI complet pour le Pi (BCM2712) : la **structure** d'un
pilote audio IOKit est documentée dans son dépôt, mais aucun registre n'est réutilisable.
