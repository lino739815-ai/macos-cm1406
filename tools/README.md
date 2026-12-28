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
| `diagnostics/journal.py` | Python 3 (stdlib) | parse un journal `MMAC1` de stage0 et note les verrous V1–V4 (lecture seule, hors machine) | `tests/test_journal.py` |
| `installer/mk_usb_image.py` | Python 3 (stdlib) | construit une image USB brute au layout GPT ChromeOS de la clé CM1406 (gabarit **non signé**, payload optionnel) + sidecar SHA-256 ; n'écrit jamais de périphérique | `tests/test_mk_usb_image.py` |
| `installer/mk_fit.py` | Python 3 (stdlib) | assemble un FIT non signé (payload stage0 + DTB, hashes SHA-256 intégrés) pour la partition noyau | `tests/test_mk_fit.py` |
| `installer/sign-kernel.sh` | bash (**sur la machine**) | empaquette et signe le FIT en image vboot via `futility` (clés dev, `--flags 0`) ; dry-run par défaut, `--execute` explicite, fichier seul | `tests/test_scripts_safety.py` |
| `installer/mk_release_bundle.py` | Python 3 (stdlib) | assemble le kit de test J1 largable en release (gabarit `.img.xz` + FIT stage0 + `SHA256SUMS` + notes honnêtes) | `tests/test_mk_release_bundle.py` |

## Utilisation

```sh
# extraire les DTB d'une image ChromeOS, depuis un PC, sans toucher au Chromebook
python3 tools/device-tree/extract_dtb.py chromeos-recovery.bin --out dtb/

# analyser un DTB (extrait, ou récupéré sur la machine)
python3 tools/device-tree/dts_scan.py dtb/dtb-0000a000.dtb | less

# relire un journal stage0 capturé (UART ou pstore) et noter les verrous V1-V4
python3 tools/diagnostics/journal.py captured.mmac1

# assembler le FIT, le signer SUR le CM1406 (shell dev ChromeOS), puis construire l'image USB
# avec le blob signé comme payload (voir docs/INSTALLER_USB.md §5, phase A)
python3 tools/installer/mk_fit.py --payload stage0.bin --dtb tarkin.dtb --out stage0.itb
bash tools/installer/sign-kernel.sh --fit stage0.itb --out kernel.bin            # dry-run : affiche le plan
bash tools/installer/sign-kernel.sh --fit stage0.itb --out kernel.bin --execute  # sur la machine uniquement
python3 tools/installer/mk_usb_image.py --out usb.img --size-mib 14336 --payload kernel.bin

# inventaire de la machine (dans un shell ChromeOS, en mode développeur)
bash tools/hardware-info/collect.sh --out ~/Downloads/inventory.txt
```

## Règles

* **Aucun outil n'écrit sur un block device.** `collect.sh` refuse un chemin `/dev/…`.
* Les sorties peuvent contenir des identifiants : elles sont masquées par défaut, mais
  **relire avant de partager**.
* Aucun outil ne dépend d'un paquet externe (stdlib Python, utilitaires de base).
