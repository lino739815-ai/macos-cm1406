# kernel — notes

Le « noyau » de ce projet est **XNU VMAPPLE patche** (`macos/cm1406/xnu/`) :
pas de noyau Linux propre au dépôt. Les notes de recherche sur le shim
(GICv3, timer, PSCI) vivent dans `macos/cm1406/soc/cm1406_platform.*` et
`docs/ARCHITECTURE.md`. Ce dossier conserve les notes d'ingénierie par
domaine (voir `research/`).
