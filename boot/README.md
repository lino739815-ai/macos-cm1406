# boot/ — chaîne de démarrage et payload

**Statut global : `RESEARCH`** (le code de `architecture/stage0/` est `DEVELOPMENT`).

Ce dossier contient **uniquement** ce qui s'exécute avant un noyau. Il ne contient aucun
firmware, ne modifie pas le firmware, et n'écrit jamais sur le stockage interne.

## Contenu

| Chemin | Rôle | Statut |
|---|---|---|
| `architecture/README.md` | conception du payload (contrat d'entrée, canaux de journal, empaquetage FIT) | `RESEARCH` |
| `architecture/stage0/` | payload de mesure : registres CPU, DT, journal, reset PSCI | `DEVELOPMENT` (compilé sur hôte via zig cc, jamais exécuté) |

## Ce qui n'est pas ici, et pourquoi

* **Pas de chargeur UEFI.** La plateforme n'a pas d'UEFI (coreboot → TF-A BL31 →
  depthcharge). Tout travail UEFI serait inapplicable.
* **Pas de copie du shim de Pectin.** `kernel/shim/el2.c` de Pectin est spécifique au
  BCM2712 (GIC-400, UART PL011, PSCI Pi) ; il est cité dans `docs/PROJECT_COMPARISON.md`
  comme **ADAPTABLE**, pas recopié.
* **Pas d'image de démarrage prête.** Produire une image « qui boote » sans avoir mesuré la
  plateforme serait exactement le mensonge que ce projet s'interdit.

## Rappel de sécurité

Toute exécution passe par une **clé USB** en mode développeur. Le retour arrière est
documenté dans `docs/BOOT_PROCESS.md` §2 et §6. Aucun script de ce dépôt ne modifie le
firmware ni une partition interne.
