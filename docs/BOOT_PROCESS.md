# BOOT_PROCESS — de coreboot à un éventuel XNU

> **Statut** : `RESEARCH`. Aucun de ces essais n'a été exécuté sur un CM1406 par ce projet.
> Toutes les commandes proposées sont **réversibles** et n'écrivent que sur une clé USB.

## 1. Chaîne de démarrage réelle `[DÉMONTRÉ]`

Source : documentation Trusted Firmware-A, plateforme `mt8189`.

```
BootROM (masque)
  → coreboot            (BL2 : init DRAM, console, chargement de BL31)
  → TF-A BL31           (EL3 : PSCI, services sécurisés)
  → depthcharge         (payload BL33, vérification vboot2, écran, menu)
      ├─ mode normal   : vérifie la signature du noyau ChromeOS (clés Google)
      └─ mode dev      : accepte un noyau signé « dev » ou non signé (selon drapeaux)
  → noyau (FIT)         : noyau + DTB + cmdline
```

Points structurels importants :

* **Pas d'UEFI.** Aucun `.efi` ne peut être exécuté.
* **Le DTB vient du payload**, pas du firmware : les DT de Chromebooks ne sont pas cuits dans le
  SPI.
* Le handoff se fait au niveau d'exception choisi par le firmware ; ChromeOS a besoin d'**EL2**
  pour KVM (ARCVM/Crostini) ⇒ `CurrentEL` valant 2 est *probable*, mais **non mesuré** ici.

## 2. Mode développeur : ce qui change, ce qui se révoque

| Action | Effet | Réversible ? |
|---|---|---|
| `Échap + Recharger + Power`, puis `Ctrl+D` | active le mode développeur | oui (désactivation = powerwash) |
| Effacement des données locales | **certain** à l'activation | non (sauvegarder avant) |
| `crossystem dev_boot_usb=1` | autorise le boot USB (`Ctrl+U`) | oui (`=0`) |
| `crossystem dev_boot_signed_only=0` | accepte un noyau non signé en mode dev | oui (`=1`) |
| Écran « OS verification is OFF » à chaque boot | friction | disparaît à la sortie du mode dev |

> Le **firmware n'est jamais modifié** : ces drapeaux vivent dans la NVRAM réinscriptible (RW),
> pas dans le SPI protégé. `crossystem` les remet à zéro.

**Prérequis avant tout essai** : clé de récupération ChromeOS créée sur une autre machine
(modèle « ASUS Chromebook CM14 »), sauvegarde des données, charge > 50 %.

## 3. Le payload « stage0 » (à écrire)

### 3.1 Responsabilités (jalon J0/J1)

1. lire `CurrentEL`, `MIDR_EL1`, `ID_AA64ISAR0/1_EL1`, `ID_AA64PFR0/1_EL1`, `ID_AA64MMFR0_EL1` ;
2. localiser son DTB (fourni dans le FIT) et en extraire `/memory`, le nœud
   `interrupt-controller` (version GIC), `chosen/stdout-path`, `reserved-memory/ramoops` ;
3. écrire un journal (`MMAC1`, voir `docs/ARCHITECTURE.md` §4) sur **au moins un** canal ;
4. redémarrer via PSCI (`SYSTEM_RESET`).

### 3.2 Canaux de journal, par ordre de préférence

| Canal | Disponibilité | Remarque |
|---|---|---|
| UART (Servo / CCD) | nécessite un accès physique au connecteur de debug | le plus fiable ; **lecture seule** côté firmware |
| `ramoops` (pstore) | région réservée décrite dans le DT | relue ensuite par ChromeOS via `/sys/fs/pstore` |
| Framebuffer laissé par depthcharge | probable (depthcharge affiche son écran) | `[THÉORIQUE]` : adresse/format à retrouver |
| Secteurs bruts de la clé USB | toujours possible | nécessite un pilote xHCI minimal — **plus tard** |

Le code de `boot/architecture/stage0/` implémente (1) et (2) et tente (3) par UART 8250/PL011 ou
`ramoops`, selon ce que le DT déclare.

### 3.3 Ce que stage0 ne fait pas

* Il ne charge pas XNU.
* Il n'écrit ni sur l'eMMC ni sur le SPI.
* Il ne « répare » rien.

## 4. Format d'image : FIT / vboot

```
[ en-tête vboot (keyblock + preamble) ]   ← signé avec les clés de dev, ou ignoré si non signé
[ données : FIT ]
    /images/kernel      = payload (stage0 ou shim+XNU)
    /images/fdt-<board> = DTB
    /configurations/default = kernel + fdt + bootargs
```

* `[THÉORIQUE]` : depthcharge doit accepter un FIT dont le « kernel » n'est pas un noyau Linux.
  C'est **la** question à trancher en premier (verrou « acceptation du payload »).
* Alternative si refus : rester sur un FIT conforme (noyau Linux minimal) qui **chaîne** sur le
  payload — approche plus lourde, à n'envisager qu'en cas d'échec.
* Outils : `futility`/`vboot_reference` (ChromeOS) pour l'enveloppe ; construction du FIT :
  `tools/installer/mk_fit.py` (`DEVELOPMENT`, structure vérifiée par `tests/test_mk_fit.py` ;
  acceptation d'un « kernel » non-Linux : `[RÉFUTÉ]` au premier essai matériel, voir ci-dessous).
* Signature hors appareil `[EXPÉRIMENTAL]` : `tools/installer/sign_offdevice.py` produit la
  même enveloppe que `futility vbutil_kernel --pack` (keyblock + preamble v2.2 + signatures
  RSA-SHA256, `--flags 0`, padding 64 Kio) en Python stdlib, avec les clés dev publiques
  fournies par chemin. Vérifié de bout en bout sur le FIT stage0 : signatures body/preamble
  re-vérifiées par le CLI OpenSSL indépendant ; blob extrait de la partition KERN-A d'une
  image USB 256 Mio construite par `mk_usb_image.py` identique octet pour octet. Reste
  `[THÉORIQUE]` : l'acceptation par depthcharge, jamais exécutée sur un CM1406.
* Condition machine pour tout essai USB (méthode `boot-nixos-on-cm1406`, fonction
  `tarkin_enable_usb_boot` de son `install.sh`) : `crossystem dev_boot_usb=1` (ou
  `dev_boot_external=1`) **et** `dev_boot_signed_only=0` — sans ces flags, depthcharge
  refuse un noyau USB signé dev et affiche une erreur avant tout chargement du payload.
  Le protocole (`docs/PROTOCOLE_TEST_USB.md` étape 0) les impose avant le premier essai.
* Écran du payload `[EXPÉRIMENTAL]` : stage0 dessine un shell d'installation (fonctions
  absentes) sur le framebuffer simplefb décrit dans le FDT quand il existe, et journalise
  le même texte en clés `ui_*` — l'affichage effectif reste `[THÉORIQUE]` tant que le
  nœud simplefb de depthcharge/Tarkin n'est pas observé. Le DTB synthétique de test porte
  le compatible de carte `google,tarkin` (matching depthcharge) ; l'arbre reste minimal.
* Premier essai matériel du FIT stage0 `[RÉFUTÉ en l'état]` : depthcharge a répondu
  « no valid image detected » (cause exacte non isolée : flags crossystem et/ou
  exigences FIT de depthcharge — vrai noyau Linux + FDT de carte appariés).
  Voie adoptée : **noyau ChromeOS stock re-signé** (`futility vbutil_kernel --repack
  --flags 0`, initramfs interne de ChromeOS conservé, racine sur p2 via
  `root=PARTUUID=%U/PARTNROFF=1`), méthode prouvée sur cette carte par
  `boot-nixos-on-cm1406` ; outil du projet : `tools/installer/build-usb-on-device.sh`
  (tourne sur le CM1406 — le binaire stock est lu sur la machine, jamais committé ni
  emporté). Son livrable est **toujours un fichier `.img`** flashable (GPT : p1 =
  noyau stock re-signé relu et vérifié dans l'image, p2 = rootfs) ; le flashage de
  la clé est une étape séparée (`dd`/Etcher/Rufus, ou `--device` en une passe).
  Variante tout-PC : `tools/windows/build.bat` (double-clic Windows) télécharge
  l'image de restauration officielle (board `TARKIN`, md5 du zip vérifié),
  re-signe le noyau stock en Python pur (repack équivalent à futility, vérifié
  de façon croisée avec `sign_offdevice`) et extrait shell/outils, modules et
  firmware du rootfs recovery (lecteur ext4 pur Python analysant aussi la
  structure des répertoires dx ; p2 écrite par un writer ext2 pur Python) pour
  produire le même `.img` — rien de Google n'est committé, tout est téléchargé
  au build. Les images recovery récentes ne contiennent plus busybox : le
  builder copie alors dash, les outils de `/bin` et leur clôture complète de
  bibliothèques ELF (`PT_INTERP` + `DT_NEEDED` transitifs) du rootfs lui-même.
  Le même pipeline tourne en CI (`.github/workflows/build-img.yml`, dispatch
  manuel) et a produit l'asset `cm1406-shell.img.xz` de la Release
  `v0.1.0-j1-boottest` (run 52364086932) — construction complète vérifiée côté
  hôte (noyau relu et re-vérifié dans le `.img`) ; le boot sur le CM1406 réel
  reste `[EXPÉRIMENTAL]` tant qu'il n'est pas confirmé. Le rootfs démarre sur
  un shell interactif (`cm1406:~#`) : les
  Depuis le shell vt2, `install-linux` installe ce système Linux comme
  `install.sh` installe NixOS — préflight (carte, boot USB, choix du disque
  USB par sysfs), artefact `system.tar.gz` vérifié par sha256 copié en RAM,
  sauvegarde du noyau signé, `pivot_root` si la cible est la clé de boot,
  GPT frais (même layout : p1 KERN-A, p2 ROOT), formatage ext4, noyau copié
  et vérifié (md5/vbutil), dépaquetage, marqueur `/etc/cm1406-installed`,
  vérification, reboot proposé ; confirmation explicite (`INSTALLER`).
  Cible USB uniquement (règle du dépôt) ; statut `[EXPÉRIMENTAL]` (script +
  tests côté hôte, procédure complète non encore confirmée sur le matériel).
  Les modules stock y
  sont chargés via le vrai kmod copié par le builder (depmod au
  build, comme le service `tarkin-modules` de NixOS décompresse + `depmod -a` au
  boot) — c'est la condition pour avoir écran (fbcon) et clavier ; l'installation
  s'automatisera ensuite par scripts lancés depuis ce shell, et l'écran menu J1
  reste la commande `installer`. Le payload stage0 bare-metal reste une référence
  J1, plus la voie de boot.
* Paramètres vérifiés sur un CM1406 réel par un projet tiers Linux (voir `docs/INSTALLER_USB.md`
  §3) : partition noyau de 64 Mio commençant au secteur 8192 (`cgpt -t kernel`, attributs
  priorité 15 / essais 1), enveloppe signée `futility vbutil_kernel` avec les clés dev de ChromeOS
  et `--flags 0` — la valeur `0x1` gèle le démarrage sur cette carte. `[DÉMONTRÉ — essais tiers]`

## 5. Contrat d'entrée vers XNU (jalon J2)

Deux pièces sont désormais spécifiées et testées, sans matériel :

* `tools/handoff/boot_args.py` — la structure `boot_args` **ARM64** exacte
  (`pexpert/pexpert/arm64/boot.h`), 1152 octets, `CommandLine` à l'offset 108.
* `tools/handoff/macho.py` — lecture d'un Mach-O ARM64, des images *fat* et des
  *filesets* (kernelcache) avec la liste des kexts embarqués.

Ce sont les formats d'entrée ; ils ne constituent pas un démarrage.

À fournir, d'après l'analyse de Pectin (`kernel/image.py`, `kernel/pack.py`) :

| Élément | Remarque |
|---|---|
| `boot_args` de la version macOS visée | structure versionnée ; toute erreur = panic immédiat |
| DT Apple | généré depuis le DT MediaTek, nœuds non conformes **détachés** |
| `/chosen/dram-size`, `random-seed`, `nvram-*`, `boot-args` | Pectin les renseigne tous |
| Trust cache | sinon AMFI refuse les binaires |
| Mappings et framebuffer | le panic region et le framebuffer ont des contraintes d'alignement |
| État du CPU | MMU désactivée, EL1, régistres système « propres » |

**Aucun de ces éléments n'est implémenté ici.** C'est le contenu du jalon J2, conditionné aux
verrous V1 (EL2), V2 (GICv3), V3 (DMA 16 KiB).

## 6. Protocole de test, phase par phase

| Phase | Objectif | Action | Critère go | Retour arrière |
|---|---|---|---|---|
| P0 | inventaire | `tools/hardware-info/collect.sh` sur ChromeOS | rapport complet, board confirmé `google,tarkin` | aucun (lecture seule) |
| P1 | outillage | parseurs + générateur de FIT sur poste de travail | tests verts | aucun |
| P2 | QEMU | shim sous `qemu-system-aarch64 -M virt,gic-version=3` | atteint son point d'entrée EL1 | aucun |
| P3 | stage0 | boot USB, `Ctrl+U` | journal lisible avec `current_el`, `midr`, `id_aa64*` | `crossystem dev_boot_usb=0` |
| P4 | décision | lecture des verrous V1–V4 | 4/4 levés ⇒ J2 ; sinon **arrêt documenté** | — |

### Journal de bord obligatoire

Chaque essai produit une entrée :

```
date, hash du payload, drapeaux crossystem, canal de journal, sortie brute, conclusion
```

## 7. Pourquoi pas d'autre voie

| Voie | Verdict |
|---|---|
| Chargeur UEFI (Anathema, OpenCore, EDK2) | `INCOMPATIBLE` : pas d'UEFI sur la plateforme |
| Remplacer le noyau ChromeOS par XNU dans le FIT officiel | `INCOMPATIBLE` : la vérification vboot exige les clés Google hors mode dev ; et le noyau Google n'est pas XNU |
| Flasher un coreboot personnalisé / UEFI ARM | **exclu** par les règles du projet (write-protect, irréversible sans programmateur) |
| Émuler x86 pour lancer macOS | hors sujet : ce serait de l'émulation, pas un portage natif, et sans accélération |
