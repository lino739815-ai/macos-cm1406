# tests/ — vérifications automatiques

**Statut : `DEVELOPMENT`** (les tests passent ; aucune exécution sur matériel).

Aucune dépendance : **Python 3.11 et la bibliothèque standard** (`unittest`) suffisent.

```sh
scripts/check.sh                       # tout
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

## Ce qui est testé, et pourquoi

| Fichier | Objet | Ce que cela empêche |
|---|---|---|
| `test_fdt.py` | parseur FDT (`tools/device-tree/fdt.py`) et scanneur | un parseur qui « a l'air » de marcher : les DTB de test sont construits octet par octet |
| `test_journal.py` | parseur de journal `MMAC1` (`tools/diagnostics/journal.py`) et décodage V1–V4 | un verdict de verrou inventé ou un champ mal décodé (fixtures synthétiques : aucune capture réelle n'existe encore) |
| `test_mk_usb_image.py` | constructeur d'image USB GPT ChromeOS (`tools/installer/mk_usb_image.py`) | une image flashable au layout faux ou silencieusement corrompue (GPT reparsé indépendamment ; aucun périphérique touché, `/dev/*` refusé) |
| `test_matrix.py` | `hardware/compatibility.json` + matrice générée | une matrice qui ment (statut `WORKING` sans preuve), un document désynchronisé |
| `test_docs.py` | présence et contenu des livrables | un dépôt qui n'a que des dossiers vides, ou une doc qui prétend un démarrage |
| `test_scripts_safety.py` | tous les `*.sh` (dont `sign-kernel.sh`) + sources de stage0 | un script capable de flasher, formater, affaiblir le boot vérifié, ou signer sans `--execute` |
| `test_mk_fit.py` | constructeur de FIT (`tools/installer/mk_fit.py`), relu par le parseur FDT du projet | un FIT mal formé, un hash qui ne correspond pas aux données, un payload accepté trop grand pour la partition noyau |
| `test_mk_release_bundle.py` | assembleur de kit de release (`tools/installer/mk_release_bundle.py`) | un bundle incomplet, des sommes fausses, ou des notes qui omettent « non signé » / le DTB synthétique |
| `fdtbuilder.py` | (aide) construction de DTB en mémoire | dépendance à `dtc` ou à un binaire commité |

## Les tests d'honnêteté

`test_docs.py::HonestyTests` échoue si un document affirme un démarrage réussi sur le
CM1406, ou si `AGENTS.md` perd ses interdictions. C'est volontaire : c'est le mode de
défaillance le plus probable d'un projet comme celui-ci.

## Ce que ces tests ne prouvent pas

* qu'un payload démarre ;
* qu'un pilote fonctionne ;
* que la matrice est **vraie** : elle est seulement **cohérente** (chaque ligne a une
  source et une prochaine étape).

Une seule chose pourra passer un composant en `WORKING` : un journal reproductible.
