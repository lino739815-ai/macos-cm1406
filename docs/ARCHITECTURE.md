# ARCHITECTURE — MEDIATEK MAC

> **Statut** : `RESEARCH`. Architecture cible et organisation du dépôt.
> Principe directeur : **un module sans justification technique n'existe pas**, et un module sans
> critère de test n'entre pas dans `DEVELOPMENT`.

## 1. Architecture logique visée (théorique)

```
┌──────────────────────────────────────────────────────────────────────┐
│  Firmware Google (inchangé, jamais flashé)                           │
│  BootROM → coreboot → TF-A BL31 (EL3, PSCI) → depthcharge            │
│  mode développeur : dev_boot_usb=1, dev_boot_signed_only=0           │
└───────────────────────────────┬──────────────────────────────────────┘
                                │  charge un FIT depuis USB
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│  MODULE 1 — boot/stage0  (payload ARM64, EL1 ou EL2)                 │
│  • mesure : CurrentEL, MIDR, ID_AA64*, carte mémoire, GIC            │
│  • journalise : UART / framebuffer firmware / ramoops / secteurs USB │
│  • ne charge rien d'autre (jalon J0-J1)                              │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ (jalon J2, seulement si V1–V4 le permettent)
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│  MODULE 2 — boot/handoff                                             │
│  • conversion DT MediaTek → DT Apple                                 │
│  • construction boot_args (version de la build macOS visée)          │
│  • carte mémoire, trust cache, mappings, framebuffer                 │
│  • shim EL1 : émulation des instructions ARM absentes                │
└───────────────────────────────┬──────────────────────────────────────┘
                                │  eret
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│  MODULE 3 — kernel/  (kernelcache VM Apple patché + pilotes injectés) │
│  patchs par symbole · keystore logiciel · routage IRQ GICv3          │
└───────────────────────────────┬──────────────────────────────────────┘
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│  MODULE 4 — hardware/ (pilotes, un sous-dossier par bloc)             │
│  storage · display · usb · input · wifi · audio · power              │
└───────────────────────────────┬──────────────────────────────────────┘
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│  MODULE 5 — graphics/  (recherche uniquement)                        │
│  framebuffer → 2D → 3D → Metal. Aucune échéance.                     │
└──────────────────────────────────────────────────────────────────────┘
```

## 2. Règles d'architecture

1. **Séparation stricte mesure / exécution.** `tools/` observe et ne modifie rien ; `boot/` exécute
   sur un support externe ; rien ne touche au firmware ni au stockage interne.
2. **Une seule source de vérité par fait.** L'état de compatibilité vit dans
   `hardware/compatibility.json` ; `docs/HARDWARE.md` en est généré (`scripts/gen_matrix.py`,
   vérifié par `tests/test_matrix.py`).
3. **Les documents sont testés.** `tests/test_docs.py` vérifie la présence des livrables et
   l'usage des statuts autorisés.
4. **Aucune dépendance externe non justifiée** : Python stdlib pour les outils, C11 pour le
   payload, `make` pour la construction.
5. **Portabilité des outils** : tout outil d'analyse doit tourner sur Linux x86_64 (poste de
   travail) **et** sur le Chromebook (mode développeur), sans privilège particulier en lecture.

## 3. Organisation du dépôt

```
.
├── README.md                  vue d'ensemble + statut réel
├── AGENTS.md                  règles non négociables (sécurité, preuves, licences)
├── CONTRIBUTING.md
├── LICENSE                    MIT (aucun logiciel Apple)
├── docs/
│   ├── FEASIBILITY.md         rapport de faisabilité (verrous V1–V4)
│   ├── HARDWARE.md            plateforme Tarkin + matrice générée
│   ├── PROJECT_COMPARISON.md  Pectin / Anathema / Tarkin, verdicts par composant
│   ├── ARCHITECTURE.md        ce document
│   ├── BOOT_PROCESS.md        chaîne de démarrage, FIT/vboot, protocole de test
│   ├── GRAPHICS.md            Mali-G57, framebuffer → Metal
│   ├── ROADMAP.md             jalons, critères d'arrêt
│   ├── etude-portage-macos-cm1406.md   analyse détaillée (document de travail)
│   └── prompt-agent-portage-cm1406.md  prompts d'exécution pour agents
├── boot/
│   ├── README.md
│   └── architecture/
│       ├── README.md          conception du payload
│       └── stage0/            code du payload de mesure (DEVELOPMENT, non exécuté)
├── kernel/
│   ├── README.md
│   └── research/              notes XNU / GICv3 / kext injection
├── hardware/
│   ├── compatibility.json     source de vérité des états
│   ├── README.md
│   ├── mediatek/ display/ storage/ usb/ wifi/ audio/   notes par bloc
├── graphics/
│   ├── README.md
│   └── research/
├── tools/
│   ├── device-tree/           parseur FDT + scanneur de DT (testé)
│   ├── hardware-info/         collecte lecture seule (ChromeOS)
│   └── diagnostics/           ce qu'il faut mesurer, et comment
├── tests/                     unittest stdlib + garde-fous
└── scripts/
    ├── check.sh               tout vérifier avant commit
    └── gen_matrix.py          régénérer docs/HARDWARE.md
```

### Pourquoi pas d'autres dossiers ?

* Pas de `firmware/` : on ne modifie pas le firmware, et on n'en stocke pas.
* Pas de `drivers/` à la racine : chaque pilote appartient à un bloc de `hardware/<bloc>/`, et
  aucun pilote n'existe encore (`NOT STARTED`) — créer des fichiers vides serait mensonger.
* Pas de `vendor/` : les arbres tiers (ChromeOS, Mesa, LLVM) sont **cités**, pas copiés.

## 4. Interfaces entre modules

| Producteur | Consommateur | Contrat |
|---|---|---|
| `boot/stage0` | humain / `tools/diagnostics` | journal structuré (clé=valeur), versionné `MMAC1` |
| `boot/handoff` | XNU | `boot_args` de la version macOS visée + DT Apple |
| `kernel/*` | XNU | symboles, patchs, kext injecté |
| `hardware/*` | XNU | IOService / IOBlockStorageDevice / IOFramebuffer |
| `tools/device-tree` | tous | arbre FDT normalisé (dict) + JSON |

Format de journal proposé (stage0) :

```
MMAC1 build=<hash> at=<iso8601> board=google,tarkin
current_el=2
midr=0x410fd4xx
id_aa64isar0=0x...
...
END
```

Le format est volontairement trivial à parser. Le parseur existe :
`tools/diagnostics/journal.py` (statut `DEVELOPMENT`, couvert par
`tests/test_journal.py`). Il accepte l'en-tête ci-dessus **et** `MMAC1 stage0`,
celui que le payload émet réellement (`boot/architecture/stage0/main.c`), ainsi
que le préfixe `MMAC1` seul des captures ramoops/pstore. Il n'a encore été
validé sur aucune capture réelle, faute d'exécution du payload sur machine.
Le décodage des verrous V1–V4 est décrit dans `tools/diagnostics/README.md`.

## 5. Ce que l'architecture **n'inclut pas**

* Un chargeur UEFI (la plateforme n'en a pas).
* Un traducteur x86 (aucun besoin : userspace arm64 natif).
* Un pilote GPU planifié (voir `docs/GRAPHICS.md`).
* Toute forme d'écriture automatique sur un disque.
