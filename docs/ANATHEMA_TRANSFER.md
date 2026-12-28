# ANATHEMA → cible ARM64 : ce qui se transfère, ce qui ne se transfère pas

> **Statut : `RESEARCH`.** Analyse structurelle + un livrable de code testé
> (`tools/handoff/boot_args.py`). Aucun démarrage de macOS n'est prétendu.
>
> Dépôt analysé : `summythq/anathema`, commit `bcd547d` (clone local, 120 277 lignes
> Rust + 26 516 lignes de scripts). Verdicts au sens de
> `docs/PROJECT_COMPARISON.md` : **REUTILISABLE / ADAPTABLE / INCOMPATIBLE / NON VERIFIE**.

## 1. Verdict global, sans détour

Anathema dit lui-même, dans son `ARCHITECTURE.md` :

```
UEFI firmware
  -> anathema-xboot            (our Rust UEFI loader)
  -> macOS 27.3 Intel kernel   (patched in memory)
  -> our kext collection
  -> launchd and macOS 27 userspace
```

C'est un loader **x86_64/UEFI**. Le code n'est pas transposable à Tarkin, pour trois
raisons indépendantes et vérifiables dans le dépôt :

| Blocage | Preuve dans le dépôt | Conséquence |
|---|---|---|
| **Pas d'UEFI sur le CM1406** | `ARCHITECTURE.md` : le loader *est* `EFI/BOOT/BOOTX64.EFI` | le CM1406 démarre en coreboot + depthcharge : il n'existe aucun point d'entrée UEFI à remplacer |
| **Noyau x86 imposé** | `crates/anathema-xboot/src/macho.rs:53` → `return Err("not an x86_64 kernel")` | il refuse explicitement un binaire ARM64 ; ses patchs sont des adresses/octets x86 (`patches.rs`) |
| **Instructions x86 en dur** | `xboot/src/main.rs:181,185,190` (`_rdrand64_step`, `_rdtsc`), `:286+` (`__cpuid`) | ne compile pas pour `aarch64-unknown-uefi`, et n'aurait aucun sens sur un A78 |

Volumétrie du loader : **17 651 lignes** (`crates/anathema-xboot`), réparties en 26 modules.

## 2. Ce qui ne se transfère **pas** (code)

| Module Anathema | Rôle | Verdict | Raison |
|---|---|---|---|
| `xboot::acpi` | tables ACPI pour le noyau | **INCOMPATIBLE** | ARM64 Apple n'utilise pas ACPI mais un **Device Tree** |
| `xboot::apple_set_os` | `_OSI("Darwin")` | **INCOMPATIBLE** | concept ACPI |
| `xboot::tsc`, `early`, `pci64`, `rebar` | TSC, above-4G, BAR | **INCOMPATIBLE** | spécifique x86/PCIe PC |
| `xboot::ssealign`, `zerodiv`, `stops`, `tco`, `s3` | quirk CPU/chipset | **INCOMPATIBLE** | ISA x86 |
| `xboot::ssealign`/`tsc`/… patches mémoire | patch d'octets par adresse | **INCOMPATIBLE** | adresses liées au kernelcache Intel |
| `xboot::boot_data` | `boot_args` **x86** | **INCOMPATIBLE** tel quel → **remplacé** (§3) | XNU ARM64 déclare une autre structure |
| `anathema-translate`, `tools/m27/aot` | recompilation arm64e → x86 | **INCOMPATIBLE** | suppose un hôte x86 + Rosetta |
| `AnathemaAMFI`, `loadkexts.c` | AMFI/Sandbox factices | **INCOMPATIBLE — et refusé par principe** | désactive les protections ; contraire à `AGENTS.md` |
| `anathema-flash`, `rootapply`, `update` | écriture disque/firmware | **INCOMPATIBLE** | hors périmètre : Phase 13 interdit les opérations destructives |

## 3. Ce qui se transfère (architecture), et ce que j'en ai fait

C'est ici que l'inspiration est réelle : **la décomposition**, pas le code.

| Principe chez Anathema | Notre équivalent | État |
|---|---|---|
| préparation des données de boot séparée du reste (`boot_data.rs`) | `tools/handoff/boot_args.py` — **ABI `boot_args` ARM64** | **fait, 14 tests verts** |
| un module par problème, nommé par le problème (`dt.rs`, `macho.rs`, `patches.rs`) | `boot/architecture/stage0/` (`fdt_min.c`, `log.c`) + `tools/device-tree/` | fait |
| patch par octets attendus, échec explicite si ça ne correspond pas | règle `AGENTS.md` : jamais de patch silencieux | règle posée |
| rapport/validation avant de démarrer (`report.rs`, crate `anathema-test`) | `tests/` (82 tests) + `scripts/check.sh` | fait |
| interrupteur à usage unique (`consume_once`) | non pertinent (pas d'ESP/FAT) | écarté |
| test de capacités avant exécution (`missing_cpu_features`) | analogue : `CurrentEL`, `ID_AA64*`, version GIC (stage0) | fait |

### 3.1 Le livrable concret : `boot_args` ARM64

`pexpert/pexpert/arm64/boot.h` (XNU) définit une structure **différente** de celle
d'Anathema. Encodée et vérifiée par `tools/handoff/boot_args.py` :

| Champ | Offset | Taille | Note |
|---|---|---|---|
| `Revision` / `Version` | 0 / 2 | 2 + 2 | 2 / 2 = `kBootArgsRevision2` |
| `virtBase`, `physBase`, `memSize`, `topOfKernelData` | 8, 16, 24, 32 | 8 chacun | alignement LP64 |
| `Video` (6 × `unsigned long`) | 40 → 80 | 48 | base, display, rowBytes, width, height, depth |
| `machineType` | 88 | 4 | **NON VERIFIE** pour MediaTek (défaut 0) |
| `deviceTreeP` | 96 | 8 | aligné à 8 |
| `deviceTreeLength` | 104 | 4 | |
| `CommandLine[]` | 108 | 1024 | `char[]` = alignement 1, **pas** 112 |
| `bootFlags` | 1136 | 8 | |
| `memSizeActual` | 1144 | 8 | |
| **total** | | **1152** | aligné à 8 |

Deux limites assumées, écrites dans l'en-tête du module :
`BOOT_LINE_LENGTH` (= `IBOOT_MAX_ENV_VAR_DATA_SIZE`) n'est **pas** dans l'arbre public —
1024 est utilisé (valeur que XNU code en dur pour le simulateur), paramétrable.
`machineType` n'a aucune valeur documentée pour MT8189 : laissé à 0, marqué non vérifié.

## 4. Ce que cette inspiration ne change pas

Même avec un loader parfaitement modularisé, les quatre verrous de
`docs/FEASIBILITY.md` restent intacts :

* **V1** `CurrentEL` : XNU ARM64 s'attend à être lancé en EL1 avec un état précis ;
* **V2** XNU ne connaît qu'**AIC**, pas GICv3 — le pire blocage logiciel ;
* **V3** pages noyau **16 Kio** vs DMA/IOMMU MediaTek ;
* **V4** affichage sans Metal : non résolu.

Anathema ne fournit aucune réponse à ces quatre points : il n'a ni GIC, ni pages 16 Kio
sur x86, et il désactive simplement les protections au lieu de les satisfaire.

## 5. Ordre de travail qui découle de cette analyse

Inspiré de la modularité d'Anathema, transposé à Tarkin, **du vérifiable vers le risqué** :

| Étape | Contenu | Statut |
|---|---|---|
| S0 | mesurer la plateforme (EL2, GIC, mémoire, DTB) | `DEVELOPMENT` (jamais exécuté) |
| S1 | décrire la mémoire + le DT pour un futur noyau | `RESEARCH` |
| S2 | produire `boot_args` ARM64 conforme | **`DEVELOPMENT` — testé** |
| S3a | **lire** un Mach-O/fat/fileset **ARM64** (kernelcache, kexts) | **`DEVELOPMENT` — testé** (`tools/handoff/macho.py`) |
| S3b | placer les segments en mémoire, résoudre le point d'entrée | `NOT STARTED` |
| S4 | shim EL1 + AIC-sur-GICv3 | `RESEARCH` — non résolu |
| S5 | pilotes (eMMC, MT7925, EC, eDP) | `NOT STARTED` |
| S6 | GPU | `NOT POSSIBLE` à ce jour |

**Aucune étape S3+ ne peut être planifiée sérieusement tant que S4 n'a pas de solution
technique.** C'est la conclusion que ce document ne cache pas.
