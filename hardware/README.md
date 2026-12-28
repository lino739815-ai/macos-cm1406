# hardware/ — blocs matériels et état du support

**Statut : `RESEARCH`.** Aucun pilote macOS n'existe pour cette plateforme.

## Source de vérité

`hardware/compatibility.json` décrit chaque composant (matériel, contrôleur, pilote Linux,
pilote macOS, état, confiance, preuve, prochaine étape). `docs/HARDWARE.md` contient une
matrice **générée** depuis ce fichier :

```sh
python3 scripts/gen_matrix.py           # régénère la matrice
python3 scripts/gen_matrix.py --check   # échoue si le document est périmé
```

Ne jamais éditer la table à la main : `tests/test_matrix.py` le détecte.

## Statuts autorisés

`NOT STARTED` · `RESEARCH` · `DEVELOPMENT` · `TESTING` · `WORKING` · `PARTIAL` ·
`BLOCKED` · `NOT POSSIBLE`

`WORKING` exige une preuve reproductible (commande + journal + date + matériel). Aucun
composant n'est `WORKING` aujourd'hui, et c'est exact.

## Blocs

| Dossier | Bloc | État |
|---|---|---|
| `mediatek/` | SoC, IRQ, horloges, énergie | `RESEARCH` |
| `display/` | écran interne eDP 1920×1200, HDMI | `RESEARCH` |
| `storage/` | eMMC (msdc), USB | `RESEARCH` |
| `usb/` | xHCI/DWC3, USB-C/A | `RESEARCH` |
| `wifi/` | MT7925 | `BLOCKED` |
| `audio/` | codec à identifier | `NOT STARTED` |

## Règle

Un pilote Linux existant **ne prouve rien** pour macOS. Il indique seulement quelles
séquences matérielles existent et où les lire.
