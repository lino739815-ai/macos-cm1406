# Contribuer

Merci de vouloir aider. Le projet est une recherche technique ; la rigueur passe avant la
fonctionnalité.

## Ce qui est utile

1. **Mesures matérielles** sur un CM1406 réel : sorties de `tools/hardware-info/collect.sh`,
   `crossystem`, `dmesg`, DT de la machine (voir `docs/HARDWARE.md`, section « À mesurer »).
2. **Extraits de l'arbre ChromeOS** (GPL-2.0) : chemins de fichiers et numéros de ligne des
   pilotes `mtk-sd`, `mtk_drm`, `mt7925`, `cros_ec`, `pinctrl-mt8189`, `clk-mt8189`.
   **Ne pas copier le code GPL dans ce dépôt** : le citer.
3. **Analyses** : GICv3 MediaTek, IOMMU/SMI et pages de 16 KiB, séquences eDP du panneau
   1920×1200, protocole EC.
4. **Tests** manquants sur `tools/device-tree/` et `tools/hardware-info/`.

## Ce qui sera refusé

* Tout binaire Apple, firmware MediaTek, dump de firmware ou clé.
* Toute contribution qui déclare un composant `WORKING` sans journal reproductible.
* Toute modification de `hardware/compatibility.json` sans source ni justification.
* Toute commande destructive (voir `AGENTS.md` §1).

## Protocole de contribution

1. Ouvrir une issue avec le statut visé (`RESEARCH` → `DEVELOPMENT` → `TESTING` → `WORKING`).
2. Une branche par sujet, un commit par étape logique.
3. `scripts/check.sh` doit passer (tests unitaires + garde-fous).
4. Décrire dans la description : ce qui est mesuré, ce qui est supposé, ce qui reste inconnu.

## Signalement de sécurité

Les données collectées peuvent contenir des identifiants matériels. Masquez-les avant tout
partage (`tools/hardware-info/collect.sh` le fait par défaut) et ne joignez jamais un dump
brut de partition interne.
