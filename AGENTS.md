# AGENTS.md — règles pour tout agent (humain ou IA) travaillant sur macos-cm1406

Ce dépôt est un **logiciel de recherche + pilote** pour faire démarrer XNU (macOS ARM64)
sur un ASUS Chromebook CM14 `CM1406` (MediaTek MT8189, carte `google,tarkin`), sur le
modèle du projet `macos_n1x` (UEFI `n1xboot.efi` + shim EL2→EL1 + AuxKC SoC + installeur
3 étapes), transposé sur une plateforme **sans UEFI** (coreboot → TF-A BL31 → depthcharge).

## 1. Règles absolues

1. **Aucune opération destructive** sur la machine cible : pas d'écriture firmware/SPI
   (la NOR `jedec,spi-nor` du BIOS ne doit jamais être touchée), pas de `flashrom`,
   pas d'écriture sur `/dev/mmcblk0` (eMMC interne) ni sur une partition interne.
   Les seuls médias écrits sont des supports externes (clé USB), et uniquement via
   une commande explicite nommant la cible.
   **Exception unique et gardée** : `installer/device/cm1406-device-install.sh`
   (lancé sur l'appareil depuis VT2) peut écrire l'eMMC interne, uniquement avec
   `--execute`, un bundle macOS présent dans la source, et deux confirmations
   tapées (nom exact du périphérique cible + phrase complète) ; dry-run par
   défaut. La NOR SPI du BIOS reste intouchable dans tous les cas.
2. **Aucun résultat inventé.** Une compilation non exécutée n'est pas « réussie ».
   Un boot non observé n'est pas « fonctionnel ». `WORKING` exige un journal reproductible.
3. **Aucun fichier Apple** (kernelcache, dyld cache, IPSW, IM4P, trustcache signé)
   ni binaire MediaTek propriétaire non redistribuable dans Git. Voir `firmware/`.
4. **Étiquetage obligatoire** : `[DÉMONTRÉ]` · `[EXPÉRIMENTAL]` · `[THÉORIQUE]` · `[INCONNU]`.
5. **Licences** : MIT ici ; GPL-2.0 (noyau Linux/ChromeOS) : ne jamais copier de code
   GPL dans le code MIT — citer fichier/ligne. macOS est licencié par Apple pour le
   matériel Apple uniquement (contrat macOS §2.J) : recherche, pas distribution.

## 2. Statuts autorisés (un seul par élément)

`NOT STARTED` · `RESEARCH` · `DEVELOPMENT` · `TESTING` · `WORKING` · `PARTIAL` ·
`BLOCKED` · `NOT POSSIBLE`

## 3. Avant de coder

1. Lire `docs/HARDWARE.md` (registres réels extraits des DTS amont) et `docs/ARCHITECTURE.md` ;
2. Vérifier le statut du composant dans `hardware/compatibility.json` ;
3. Écrire d'abord le test, puis le code ; exécuter `scripts/check.sh` avant commit.

## 4. Style

* C11/C++20 (freestanding pour `boot/stage0`), Python ≥ 3.11 stdlib uniquement pour les outils.
* Outils en **lecture seule** par défaut ; toute écriture exige `--execute` et une cible nommée.
* Scripts shell : `set -euo pipefail`, aucun `curl | sh`.
* Données personnelles (serial, MAC, UUID) **masquées** dans les rapports.

## 5. Ce que ce dépôt ne fera jamais

* Prétendre que macOS démarre sur le CM1406 sans journal reproductible.
* Présenter un pilote Linux comme un pilote macOS.
* Promettre du Metal sur Mali-G57 : aucun backend n'existe (voir `macos/metal/`).
* Écrire sur le firmware/SPI (interdiction absolue), ou sur l'eMMC interne
  hors l'installateur guardé `installer/device/` décrit en §1.
