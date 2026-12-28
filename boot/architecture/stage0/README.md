# stage0 — payload de mesure (Tarkin)

**Statut : `DEVELOPMENT`.** Ce code a été **compilé sur hôte** avec zig cc (cible
`aarch64-freestanding` générique, voir §Construction ; la voie GNU ci-dessous n'a pas été
essayée dans l'environnement de développement) mais **jamais exécuté** sur un CM1406.
Il ne doit donc être présenté nulle part comme fonctionnel.

## Ce que ce payload fait

1. lit `CurrentEL`, `MIDR_EL1`, `MPIDR_EL1`, `ID_AA64ISAR0/1_EL1`, `ID_AA64PFR0/1_EL1`,
   `ID_AA64MMFR0_EL1`, `CNTFRQ_EL0` ;
2. lit le Device Tree reçu en `x0` : `model`, `/memory`, nœud `interrupt-controller`
   (génération GIC), nœud série (`pl011` ou `ns16550`/`8250`), `reserved-memory/ramoops` ;
3. émet un journal `MMAC1` sur le premier canal disponible :
   * UART **déjà configuré par le firmware** (aucun baud n'est programmé : hypothèse
     explicite, voir plus bas),
   * sinon la **fin** de la région `ramoops` (relisible par ChromeOS via
     `/sys/fs/pstore`) — sur CM1406, cette zone survit à un redémarrage à chaud (un appui long
     sur Power l'efface), déjà observé sur matériel par un projet tiers (`docs/INSTALLER_USB.md` §3) ;
4. redémarre par PSCI (`SYSTEM_RESET`), conduit `smc` par défaut.

## Ce que ce payload ne fait pas

* il ne charge pas de noyau ;
* il n'écrit **ni sur l'eMMC, ni sur le SPI, ni sur une partition** ;
* il n'active ni MMU, ni caches, ni interruptions ;
* il ne « répare » rien.

## Hypothèses explicites (à valider)

| Hypothèse | Conséquence si fausse |
|---|---|
| le stage précédent passe le DTB en `x0` | `fdt=invalid-or-absent` dans le journal ; il faudra la vraie convention |
| l'UART est déjà initialisé par le firmware | écriture silencieuse (pas de baud à programmer ici) |
| `reg` décrit des adresses 64 bits avec 2/1–2/2 cellules | adresses erronées ; le journal affichera les cellules lues |
| `ramoops` est déclaré et fait ≥ 8 Kio | repli sur UART uniquement |
| PSCI passe par `smc` | utiliser `make PSCI_CONDUIT_HVC=1` |

## Construction

```sh
# toolchain croisé requis (gcc-aarch64-linux-gnu ou GNU Arm toolchain)
make LOAD_ADDR=0x40080000
```

Alternative testée dans l'environnement de développement (aucun gcc AArch64 n'y est
installable) : zig cc via PyPI, cible `aarch64-freestanding` générique. Le payload a été
compilé ainsi (5680 octets, SHA-256 `dc7ae0f5…` pour ce build) — compilation vérifiée,
exécution sur machine toujours pas :

```sh
pip install --user ziglang   # ou zig système, même version de commandes
ZIG="python3 -m ziglang"
$ZIG cc -target aarch64-freestanding -mcpu=generic -c start.S -o start.o
for f in main log fdt_min ui; do
  $ZIG cc -target aarch64-freestanding -mcpu=generic -std=c11 -O2 -ffreestanding \
    -fno-builtin -nostdlib -mgeneral-regs-only -fno-stack-protector -fno-pic \
    -mno-outline-atomics -c $f.c -o $f.o
done
$ZIG cc -target aarch64-freestanding -nostdlib -T linker.ld -Wl,--build-id=none \
  -o stage0.elf start.o main.o log.o fdt_min.o
$ZIG objcopy -O binary stage0.elf stage0.bin
```

Le payload dessine aussi un shell d'interface d'installation (jalon J1) : si le FDT
contient un nœud `simplefb`/`framebuffer`, l'écran (barre de titre, menu d'étapes,
panneau de description, barre de statut) est rendu en texte 5×7 sur le framebuffer et
reste affiché ~15 s avant le reset PSCI ; dans tous les cas, le même texte est
journalisé en clés `ui_*` (et `fb_*` décrit le nœud framebuffer trouvé). C'est un shell :
aucune fonction derrière l'interface n'est implémentée et rien n'est écrit sur disque.
Affichage effectif sur Tarkin : `[THÉORIQUE]` tant qu'un nœud simplefb passé par
depthcharge n'a pas été observé dans le journal.

L'adresse de chargement **doit** correspondre à celle utilisée par l'empaquetage
FIT/vboot (voir `docs/BOOT_PROCESS.md` §4). `0x40080000` est un espace réservé qui n'a
aucune signification sur Tarkin tant que la carte mémoire n'a pas été mesurée.

## Journal attendu

```
MMAC1 stage0
current_el=2
dtb=0x00000000........
midr=0x00000000410fd4..
mpidr=0x0000000080000000
id_aa64isar0=0x...
id_aa64isar1=0x...
id_aa64pfr0=0x...
id_aa64pfr1=0x...
id_aa64mmfr0=0x...
cntfrq=24000000
dt_address_cells=2
dt_size_cells=2
model=...
memory_base=0x... memory_size=0x...
irq_controller=arm,gic-v3
uart=16550
ramoops=not-found
log_bytes=...
log_overflow=0
END
```

## Lecture des résultats (ce que chaque champ décide)

| Champ | Verrou | Lecture |
|---|---|---|
| `current_el` | V1 | `2` ⇒ un shim EL2 est possible ; `1` ⇒ patchs EL1 seulement |
| `id_aa64isar1` PAC : `APA` [7:4] / `API` [11:8] | — | les deux à `0` ⇒ PAC absent ⇒ patch des sites PAC |
| `id_aa64isar0` FlagM : `TS` [55:52] | — | `0b0000` ⇒ émulation FlagM nécessaire (déjà écrite par Pectin) ; `0b0001`/`0b0010` ⇒ présent |
| `id_aa64mmfr0` bits 23:20 (`TGran16`) | V3 | `0b0001`/`0b0010` ⇒ granule 16 K supporté par le CPU (nécessaire, non suffisant) ; `0b0000` ⇒ non supporté |
| `irq_controller` | V2 | `arm,gic-v3` ⇒ code GICv3 à écrire |
| `memory_base/size` | — | base du modèle mémoire du futur `boot_args` |

## Comment l'exécuter (procédure, non testée ici)

1. construire le FIT (`tools/installer/mk_fit.py --payload stage0.bin --dtb <dtb Tarkin>`), le
   signer **sur la machine** (`tools/installer/sign-kernel.sh`, voir `docs/INSTALLER_USB.md` §5
   phase A), puis l'image USB (`tools/installer/mk_usb_image.py --payload <blob signé>`) ;
2. écrire cette image sur une **clé USB** (jamais sur l'eMMC) ;
3. mode développeur, `crossystem dev_boot_usb=1 dev_boot_signed_only=0` ;
4. démarrer, `Ctrl+U` ;
5. récupérer le journal (UART Servo, ou `/sys/fs/pstore` après retour sous ChromeOS) ;
6. **retour arrière** : `crossystem dev_boot_usb=0 dev_boot_signed_only=1`.

Voir `docs/BOOT_PROCESS.md` §6 pour les critères go/no-go.
