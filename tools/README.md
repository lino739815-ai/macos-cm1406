# tools/ — outils de mesure et d'analyse

**Statut : `DEVELOPMENT`.** Les outils de ce dossier sont en **lecture seule** : ils
observent la machine, ils ne la modifient pas.

| Outil | Langage | Rôle | Tests |
|---|---|---|---|
| `device-tree/fdt.py` | Python 3 (stdlib) | parseur FDT/DTB minimal et strict | `tests/test_fdt.py` |
| `device-tree/dts_scan.py` | Python 3 (stdlib) | résumé JSON d'un DTB : GIC, mémoire, mmc, i2c, usb, wifi, ramoops | `tests/test_fdt.py` |
| `hardware-info/collect.sh` | bash | inventaire ChromeOS lecture seule, identifiants masqués | `tests/test_scripts_safety.py` |
| `diagnostics/` | doc | ce qu'il faut mesurer, et comment lire le journal de stage0 | — |

## Utilisation

```sh
# analyser un DTB extrait de la machine (ou du dépôt ChromeOS)
python3 tools/device-tree/dts_scan.py board.dtb | less

# inventaire de la machine (dans un shell ChromeOS, en mode développeur)
bash tools/hardware-info/collect.sh --out ~/Downloads/inventory.txt
```

## Règles

* **Aucun outil n'écrit sur un block device.** `collect.sh` refuse un chemin `/dev/…`.
* Les sorties peuvent contenir des identifiants : elles sont masquées par défaut, mais
  **relire avant de partager**.
* Aucun outil ne dépend d'un paquet externe (stdlib Python, utilitaires de base).
