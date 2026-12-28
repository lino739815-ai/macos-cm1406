# boot/architecture — conception du payload

**Statut : `RESEARCH`.** Aucun de ces contrats n'a été vérifié sur un CM1406.

## 1. Découpage

| Étage | Rôle | Statut |
|---|---|---|
| **stage0** | mesurer (registres, DT, mémoire, GIC) et journaliser ; redémarrer | `DEVELOPMENT` |
| **handoff** | convertir le DT en DT Apple, construire `boot_args`, trust cache, mappings, shim EL1 | `NOT STARTED` |
| **XNU** | entrée du kernelcache patché | `NOT STARTED` |

Le découpage est volontaire : **stage0 est utile même si tout le reste échoue**, et il est
100 % réversible. Il ne dépend d'aucun composant Apple.

## 2. Contrat d'entrée supposé de stage0

```
x0 = adresse physique du DTB
MMU désactivée, caches désactivés, un seul cœur actif, EL1 ou EL2
pile non fournie (le payload installe la sienne)
```

`[THÉORIQUE]` — c'est la convention usuelle d'un payload ARM64 (proche de la convention du
noyau Linux). Elle doit être confirmée par le premier essai : si `fdt=invalid-or-absent`
apparaît, la convention réelle diffère.

## 3. Canaux de journal, par ordre de préférence

| Canal | Prérequis | Risque |
|---|---|---|
| UART (Servo/CCD) | accès au connecteur de debug ; UART déjà initialisé | aucun sur la machine |
| `ramoops`/pstore | nœud `ramoops` dans le DT, région ≥ 8 Kio | écrase un ancien journal de crash *si* la région est minuscule (on écrit à la fin) |
| Framebuffer laissé par depthcharge | adresse/format à retrouver | aucun |
| Secteurs bruts de la clé USB | pilote xHCI minimal | écrit uniquement la clé |

Stage0 implémente les deux premiers.

## 4. Empaquetage (à écrire)

```
FIT
├── /images/kernel        = stage0.bin (puis handoff+XNU)
├── /images/fdt-tarkin    = mt8189-skywalker-tarkin.dtb
└── /configurations/default = kernel + fdt + bootargs
```

Enveloppe vboot (keyblock/preamble) : produite avec `futility`/`vboot_reference`.
`[THÉORIQUE]` : depthcharge doit accepter un « noyau » qui n'est pas Linux. C'est le
**premier point à trancher** (voir `docs/BOOT_PROCESS.md` §4).

## 5. Ce que le handoff devra produire (rappel)

D'après l'analyse de Pectin (`kernel/image.py`, `kernel/pack.py`, `platform/device-tree/`) :

* `boot_args` de la version macOS visée (structure versionnée) ;
* DT Apple (`/device-tree/...`, `/chosen/dram-size`, `random-seed`, `nvram-*`, `boot-args`) ;
* trust cache ;
* mappings et framebuffer ;
* shim EL1 pour les instructions ARM absentes du CPU.

Rien de tout cela n'est implémenté ici, et rien ne le sera avant que les verrous V1–V4 de
`docs/FEASIBILITY.md` §9.2 soient mesurés.
