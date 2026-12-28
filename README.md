# macos-cm1406

Faire tourner **macOS sur l'Acer Chromebook CM1406**, en s'inspirant de deux projets de référence :

- [**Anathema**](https://github.com/summythq/anathema) : un **chargeur UEFI en Rust** qui démarre directement le kernel macOS sur PC, sans OpenCore.
- [**Pectin**](https://github.com/Cosmo/pectin) : macOS sur du matériel non-Apple, avec intégration matérielle et un pipeline d'installation simple.

## Important : le processeur est un MT8189 (ARM64)

Le CM1406 est équipé d'un **MediaTek MT8189** (Kompanio 540) : un SoC **ARM64**
(octa-core Cortex-A78/A55 + Mali-G57). Le modèle pertinent est donc **Pectin
(macOS arm64 sur ARM)**, pas Anathema (x86_64). Le loader est une **application
UEFI arm64** (cible `aarch64-unknown-uefi`). Anathema reste une référence pour la
**structure** du loader UEFI Rust.

## Objectif final

Une **clé USB de démarrage** qui :

1. boote sur le Chromebook CM1406 via le **bootloader UEFI déjà présent** (un
   **bootloader UEFI perso** développé avec l'équipe — on ne le remplace pas, on
   s'appuie dessus) ;
2. démarre un **loader UEFI** (Rust, arm64) qui charge le kernel macOS arm64 et
   notre collection de kexts ;
3. permet depuis cette clé d'**installer notre version de macOS** (kernel +
   kexts/drivers) sur le SSD interne du Chromebook ;
4. laisse une configuration persistante pour que le Chromebook redémarre ensuite
   directement dans macOS.

## Stack choisie

| Composant | Langage | Inspiration |
| --- | --- | --- |
| Chargeur UEFI (`cm1406-xboot`) | Rust | Anathema (`anathema-xboot`) |
| Outils d'install / préparation de la clé | Python | Pectin (`pectin-prepare`) |
| Kexts / drivers | C / C++ (kext) | Pectin (collection de kexts) |

## État du projet

- **Phase 1 : architecture et documentation** — fait.
- **Phase 2 : squelette du loader** — fait. Le crate `bootloader/` (`cm1406-xboot`)
  est compilable en `aarch64-unknown-uefi` (cible MT8189) avec scripts de build
  (`build.sh`) et de test QEMU (`qemu-test.sh`).
- **Phase 3 : handoff réel au kernel** — fait (code). Le loader ouvre le
  filesystem UEFI, charge le kernel arm64 (mach-o, `LC_MAIN`), construit args +
  device tree et fait `ExitBootServices` + jump arm64. Les composants
  matériels/macOS spécifiques (DT MT8189 complet, args complets, protocole
  arm64 exact) sont marqués `TODO(phase 4)`.
- Voir [`ARCHITECTURE.md`](ARCHITECTURE.md) pour la vue d'ensemble, et le
  dossier [`docs/`](docs/) pour les détails (flux de boot, installer, pipeline,
  matériel).

## Dépôt

```
macos-cm1406/
├── README.md                 # ce fichier
├── ARCHITECTURE.md           # vue d'ensemble + flux de boot (arm64)
├── docs/
│   ├── BOOT_FLOW.md          # détail du flux de boot UEFI -> loader -> kernel
│   ├── INSTALLER.md          # fonctionnement de la clé USB d'installation
│   ├── PIPELINE.md           # pipeline de build : image macOS, loader, kexts, clé
│   └── HARDWARE.md           # notes sur le CM1406, MT8189, UEFI, pilotes
├── bootloader/               # loader UEFI Rust cm1406-xboot (phases 2-3)
├── kexts/                    # collection de kexts/drivers (à venir)
└── tools/                    # outils d'install/préparation (à venir)
```

## Roadmap

1. **Architecture & docs** — fait.
2. **Squelette du loader** — fait (compilable `aarch64-unknown-uefi`, scripts
   build + QEMU, handoff en stub).
3. **Handoff réel au kernel** — device tree, args, chargement arm64, kexts,
   `ExitBootServices` + jump.
4. **Pipeline** — scripts pour obtenir/vérifier l'image macOS, build du loader,
   build des kexts.
5. **Installer** — `tools/` pour assembler la clé USB et installer sur le SSD interne.
6. **Kexts CM1406** — pilotes pour l'écran, clavier/pavé tactile, Wi-Fi, audio,
   batterie, etc.
7. **Premier boot sur le matériel réel.**

> Avertissement : logiciel expérimental, non audité. Utilise des comptes/mots de
> passe de test uniquement. L'installateur peut effacer des disques.
