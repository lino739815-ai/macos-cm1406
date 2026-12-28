# tools/hardware-info — inventaire lecture seule

**Statut : `DEVELOPMENT`.** Testé statiquement (`tests/test_scripts_safety.py`), **pas**
encore exécuté sur un CM1406.

## Ce que fait `collect.sh`

Il lit (sans privilège particulier) :

* `crossystem` — firmware, mode développeur, write-protect, `board_id`, `sku_id` ;
* `/proc/cpuinfo`, `/proc/meminfo`, `/sys/firmware/memmap` ;
* le Device Tree (`/proc/device-tree/*`), notamment le nœud `interrupt-controller` ;
* `lsblk`, `/proc/partitions` (énumération seulement) ;
* `dmesg` filtré (gic, msdc, mmc, edp, dsi, mt7925, cros_ec, thermal, pcie, drm) ;
* `/proc/asound/cards`, `/proc/bus/input/devices`, `lspci -nn`, `ectool version`.

## Ce qu'il ne fait pas

* pas de `sudo` ;
* pas d'écriture sur disque/partition/firmware ;
* pas de modification de `crossystem` ;
* il refuse un `--out` pointant vers `/dev/...`.

## Masquage

Trois familles sont masquées avant écriture : adresses MAC, chaînes `serial…`, et suites
hexadécimales ≥ 16 caractères. **Cela ne garantit pas l'anonymat complet** : relire le
rapport avant de le publier (modèle, version firmware, taille de disque peuvent suffire à
identifier une machine).

## Sortie

```sh
bash collect.sh                      # sur stdout
bash collect.sh --out ~/inv.txt      # dans un fichier
```

Le rapport commence par `== MEDIATEK MAC inventory ==` et se termine par
`== end of report ==`.

## Ce qu'on cherche dans le rapport

| Indice | Pourquoi |
|---|---|
| `mainfw_type=developer`, `devsw_boot=1` | mode développeur actif |
| `wp_status` | write-protect : on ne le touche **jamais** |
| nœud `interrupt-controller` = `arm,gic-v3` | verrou V2 |
| `xhci` / `dwc3` dans `dmesg` | faisabilité du stockage USB |
| `mt7925` + bus (PCIe/SDIO) | contournement réseau |
| entrées `input` | clavier (EC) et pavé (I²C-HID) |
| codec dans `/proc/asound/cards` | identification du bloc audio |
