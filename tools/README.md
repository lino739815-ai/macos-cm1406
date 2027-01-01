# tools — outils hôte et appareil

| Chemin | Rôle | Statut |
|---|---|---|
| `tools/device-tree/fdt.py` | parseur/constructeur DTB (libfdt) | DEVELOPMENT |
| `tools/device-tree/extract_dtb.py` | extraction des DTB d'une image ChromeOS (lecture seule) | DEVELOPMENT |
| `tools/device-tree/dts_scan.py` | inventaire JSON des nœuds DTS amont | DEVELOPMENT |
| `tools/device-tree/adt.py` | conversion DTB Linux → DT Apple (ADT) pour XNU | DEVELOPMENT |
| `tools/handoff/boot_args.py` | encodeur `boot_args` arm64 (xnu-12377.1.9 `pexpert/arm64/boot.h`) | DEVELOPMENT |
| `tools/handoff/macho.py` | lecteur Mach-O arm64/fat/kernelcache fileset (lecture seule) | DEVELOPMENT |
| `tools/installer/sign_payload.py` | signature vboot2 via futility (optionnelle) | DEVELOPMENT |
| `tools/hardware-info/collect.sh` | inventaire ChromeOS lecture seule, données masquées | DEVELOPMENT |
