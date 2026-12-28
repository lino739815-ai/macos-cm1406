# tools/

Outils **Python** d'installation et de préparation, inspirés de
`pectin-prepare`.

## Outils prévus

| Outil | Rôle |
| --- | --- |
| `fetch_macos.py` | acquérir + vérifier l'image macOS |
| `build_loader.sh` | build du loader Rust vers `x86_64-unknown-uefi` |
| `build_kexts.py` | build + empaquetage de la collection de kexts |
| `make_installer.py` | assemblage de la clé USB d'installation |
| `install.sh` | installation sur le SSD interne (lancé par l'installer) |

## État

**À venir.** Les spécifications sont dans
[`../docs/PIPELINE.md`](../docs/PIPELINE.md) et
[`../docs/INSTALLER.md`](../docs/INSTALLER.md).

## Contraintes

- l'installation **efface le disque interne** : prévoir une confirmation et
  une documentation de retour en ChromeOS ;
- vérifier l'image macOS avant écriture.

Voir [`../ARCHITECTURE.md`](../ARCHITECTURE.md).
