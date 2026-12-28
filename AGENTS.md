# AGENTS.md — règles pour tout agent (humain ou IA) travaillant sur MEDIATEK MAC

Ce dépôt est une **recherche**. Il ne contient aucun logiciel Apple et ne doit pas en contenir.

## 1. Règles absolues

1. **Aucune opération destructive** sur la machine cible : pas d'écriture firmware/SPI, pas de
   `flashrom`, pas d'écriture sur `/dev/mmcblk0` ni sur une partition interne, pas de
   remplacement du système en place. Les seuls médias écrits sont des supports de test
   externes (clé USB).
2. **Aucun résultat inventé.** Une compilation non exécutée n'est pas « réussie ». Un boot non
   observé n'est pas « fonctionnel ». Un composant sans test porte un statut honnête.
3. **Aucun fichier Apple** (kernelcache, dyld cache, IPA, IM4P, firmware) ni binaire MediaTek
   propriétaire dans Git. Les entrées nécessaires sont fournies par l'utilisateur, hors dépôt.
4. **Étiquetage obligatoire** de chaque affirmation technique :
   `[DÉMONTRÉ]` (source ou essai reproductible), `[EXPÉRIMENTAL]` (code/essai partiel),
   `[THÉORIQUE]` (raisonnement), `[INCONNU]`.
5. **Licences** : respecter MIT (Pectin, Anathema), GPL-2.0 (noyau Linux/ChromeOS : ne pas
   copier de code GPL dans ce dépôt MIT — citer le fichier et le numéro de ligne à la place),
   et le contrat de licence macOS (usage restreint au matériel Apple).

## 2. Statuts autorisés (un seul par élément)

`NOT STARTED` · `RESEARCH` · `DEVELOPMENT` · `TESTING` · `WORKING` · `PARTIAL` ·
`BLOCKED` · `NOT POSSIBLE`

* `WORKING` exige une **preuve reproductible** : commande, journal, date, matériel.
* `BLOCKED` = dépendance externe absente (pilote inexistant, information manquante).
* `NOT POSSIBLE` = impossibilité structurelle démontrée (ex. Secure Enclave).

## 3. Avant de coder

1. lire `docs/FEASIBILITY.md` et `docs/HARDWARE.md` ;
2. vérifier que le composant visé a un statut compatible avec du code (`DEVELOPMENT` ou plus) ;
3. écrire d'abord le test (ou le critère d'acceptation) puis le code ;
4. exécuter `scripts/check.sh` avant toute proposition de commit.

## 4. Style

* Code : C11/C++20, Rust éventuel, Python 3.11 ; pas de dépendance externe non justifiée.
* Les outils doivent être **lisibles en lecture seule** par défaut ; toute écriture exige un
  drapeau explicite (`--execute`) et une cible nommée par l'utilisateur.
* Les scripts shell : `set -euo pipefail`, aucun `curl | sh`.
* Toute donnée personnelle (serial, MAC, UUID de partition) est **masquée** dans les rapports.

## 5. Ce que ce dépôt ne fera jamais

* Prétendre que macOS démarre sur le CM1406 sans preuve.
* Réutiliser du code Intel/AMD d'Anathema pour une cible ARM64.
* Présenter un pilote Linux comme un pilote macOS.
* Promettre une accélération graphique Metal sur Mali.
