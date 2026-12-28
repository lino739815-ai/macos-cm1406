# tools/ — outils de mesure et d'analyse

**Statut : `DEVELOPMENT`.** Les outils de ce dossier sont en **lecture seule** : ils
observent la machine, ils ne la modifient pas.

| Outil | Langage | Rôle | Tests |
|---|---|---|---|
| `device-tree/fdt.py` | Python 3 (stdlib) | parseur FDT/DTB minimal et strict | `tests/test_fdt.py` |
| `device-tree/dts_scan.py` | Python 3 (stdlib) | résumé JSON d'un DTB : GIC, mémoire, mmc, i2c, usb, wifi, ramoops | `tests/test_fdt.py` |
| `handoff/macho.py` | Python 3 (stdlib) | lit un Mach-O ARM64, une image *fat*, un *fileset* (kernelcache) ; aucune mise en mémoire | `tests/test_macho.py` |
| `handoff/boot_args.py` | Python 3 (stdlib) | encode la structure `boot_args` ARM64 (ABI XNU), sans démarrer de noyau | `tests/test_boot_args.py` |
| `device-tree/extract_dtb.py` | Python 3 (stdlib) | extrait les DTB d'une image (recovery ChromeOS, blob noyau) — sans toucher à la machine | `tests/test_extract_dtb.py` |
| `hardware-info/collect.sh` | bash | inventaire ChromeOS lecture seule, identifiants masqués | `tests/test_scripts_safety.py` |
| `diagnostics/` | doc | ce qu'il faut mesurer, et comment lire le journal de stage0 | — |

## Utilisation

```sh
# extraire les DTB d'une image ChromeOS, depuis un PC, sans toucher au Chromebook
python3 tools/device-tree/extract_dtb.py chromeos-recovery.bin --out dtb/

# analyser un DTB (extrait, ou récupéré sur la machine)
python3 tools/device-tree/dts_scan.py dtb/dtb-0000a000.dtb | less

# inventaire de la machine (dans un shell ChromeOS, en mode développeur)
bash tools/hardware-info/collect.sh --out ~/Downloads/inventory.txt
```

## Règles

* **Aucun outil n'écrit sur un block device.** `collect.sh` refuse un chemin `/dev/…`.
* Les sorties peuvent contenir des identifiants : elles sont masquées par défaut, mais
  **relire avant de partager**.
* Aucun outil ne dépend d'un paquet externe (stdlib Python, utilitaires de base).
