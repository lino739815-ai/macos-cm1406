# INSTALLER_USB — clé USB d'installation : méthode CM1406 éprouvée et transposition macOS

> **Statut du document** : `RESEARCH` — analyse terminée le 2026-12-28, à partir des dépôts publics
> de codebutnotnerd (sources citées) et de la documentation ChromiumOS.
> Étiquettes : `[DÉMONTRÉ]` · `[EXPÉRIMENTAL]` · `[THÉORIQUE]` · `[INCONNU]` (voir `AGENTS.md` §1.4).

---

## 1. Objectif et réponse courte

**Objectif visé** (formulé par le propriétaire du projet) : produire une image flashable sur une clé
USB, cette clé servant d'« installateur » capable d'installer macOS sur l'eMMC de l'ASUS CM1406,
en s'inspirant des projets de [codebutnotnerd](https://github.com/codebutnotnerd).

**Réponse courte, en trois temps.**

1. L'**empaquetage USB bootable par depthcharge** est `[DÉMONTRÉ]` sur cette machine précise — mais
   pour Linux : codebutnotnerd démarre Arch/NixOS/Raye depuis une clé USB sur un vrai CM1406, et ses
   notes de terrain (§3) lèvent plusieurs inconnues de notre propre roadmap.
2. La partie « **installateur macOS** » n'existe pas encore : elle suppose un XNU qui démarre sur
   MT8189 (jalons J2/J3, non commencés) et un pilote de stockage pour l'eMMC (J4). Aucune image ne
   peut être honnêtement présentée comme un installateur macOS aujourd'hui.
3. Ce qui est transposable dès maintenant, c'est la **chaîne d'empaquetage** : GPT ChromeOS de la
   clé, enveloppe vboot signée `futility` (clés dev, `--flags 0`), procédure de boot dev-mode,
   vérification par somme de contrôle. Notre constructeur `tools/installer/mk_usb_image.py`
   implémente cette partie `[EXPÉRIMENTAL]` (non signé, sans payload réel : voir §5).

## 2. Ce que fait codebutnotnerd (sources)

Ses dépôts publics ne concernent pas macOS : ce sont des projets **Linux sur CM1406**, ce qui les
rend directement pertinents pour la mécanique de boot USB de cette carte.

| Dépôt | Contenu | Licence (d'après `LICENSE`) |
|---|---|---|
| `boot-arch-linux-on-CM1406-asus-without-using-ssh` | Arch Linux ARM sur clé USB, installateur depuis ChromeOS | PolyForm Noncommercial 1.0.0 |
| `boot-nixos-on-cm1406` | NixOS sur CM1406, dont `install-emmc.sh` | MIT |
| `boot-raye-linux-on-cm1406` | Raye Linux (base Debian) sur clé USB | MIT |
| `brickedthebricklikeabrick` | Variante du projet Arch + image USB construite en CI (`.img.xz`) | MIT (à confirmer dans le détail) |
| `panpanpanpan` | Un workflow GitHub Actions de compilation d'un noyau panfrost | aucune |

### 2.1 Méthode du dépôt Arch (la plus documentée)

L'installateur tourne **depuis ChromeOS** en mode développeur (crosh → `shell`, ou VT2), sans
ordinateur secondaire ni SSH (`README.md` du dépôt). Étapes, avec les lignes de
`install/install-usb.sh` où elles apparaissent :

1. Télécharger le rootfs Arch Linux ARM et le **vérifier par signature GPG** (repli miroirs http
   avec `.md5` et avertissements explicites si la signature est invérifiable).
2. **Refuser le disque interne** : `[[ "$DEV" =~ mmcblk ]] && die "…internal eMMC…"` (ligne 207) ;
   confirmation en retapant le chemin du périphérique ; refus des clés simplement montées ou occupées.
3. Exiger les **clés de signature dev** de ChromeOS (`/usr/share/vboot/devkeys/kernel.keyblock`,
   `kernel_data_key.vbprivk`, lignes 218–220).
4. **Réemballer le noyau ChromeOS en cours d'exécution** : `futility vbutil_kernel --repack` avec
   ces clés, une ligne de commande personnalisée (`root=PARTUUID=%U/PARTNROFF=1 …`) et
   **`--flags 0`** (lignes 717–723), puis `--verify` et contrôle de taille (≤ 64 Mio).
5. Partitionner la clé en **GPT ChromeOS** : `cgpt create`, `cgpt boot -p`, partition 1 type
   `kernel` nommée `KERN-A` au secteur 8192, taille 131072 secteurs (64 Mio), attributs
   priorité 15 / essais 1 / succès 1 ; partition 2 type `data` nommée `ALARM` à partir du
   secteur 139264 jusqu'à 2048 secteurs avant la fin (lignes 783–792).
6. Activer le boot USB : `dev_boot_usb`/`dev_boot_external=1`, `dev_boot_signed_only=0`.
7. Écrire le noyau signé en partition 1 et **vérifier par relecture** ; rootfs ext4 en partition 2,
   modules et firmware du noyau stock copiés.
8. Au boot (écran de vérification → `Ctrl+U`), depthcharge charge le noyau de la clé ; un service
   « first boot » termine l'installation (20–60 min, Wi-Fi requis), puis l'utilisateur choisit son
   bureau. ChromeOS reste intact sur l'eMMC interne.

### 2.2 Variante « image prête à flasher »

Le dépôt `brickedthebricklikeabrick` ajoute `docs/BUILD-IMAGE.md` : même système, mais l'image USB
complète (`.img.xz` + `.sha256`) est construite par GitHub Actions (runner ARM64) et flashée avec
Device Recovery Utility ou `dd` vers la clé entière. Le document précise qu'il ne s'agit **pas**
d'un installateur pour l'eMMC interne et que l'image ne touche ni au mode développeur ni aux
drapeaux firmware.

### 2.3 Variante NixOS

`boot-nixos-on-cm1406` suit le même principe (image USB), avec un script `install-emmc.sh` qui,
lui, installe sur l'eMMC interne. Son détail n'a pas été audité ici (`NON VÉRIFIÉ`) ; il est de
toute façon hors périmètre pour nos outils (§6).

## 3. Faits CM1406 vérifiés sur matériel (par l'auteur de ces dépôts)

Source : `notes/tarkin-findings.md` du dépôt Arch, issues d'essais sur un CM1406 réel.
Étiquette : `[DÉMONTRÉ]` **par ces essais tiers, non reproduits dans ce projet** — à re-vérifier
lors de nos propres jalons (§7), mais suffisants comme hypothèses de travail sourcées.

| Fait | Détail |
|---|---|
| Boot USB depthcharge | Fonctionne en mode développeur (`Ctrl+U` à l'écran de vérification) |
| Signature vboot | `futility vbutil_kernel --repack` avec les clés dev : succès ; **`--flags 0` requis** — avec `0x1`, la machine se fige juste après « jumping to kernel » |
| Canal pstore | Un redémarrage à chaud conserve `/sys/fs/pstore/console-ramoops-0` ; un appui long sur Power l'efface |
| eMMC interne | `mmcblk0` 116 Go : p1 STATE, p2/p4 noyaux (32 Mio), p3/p5 racines, p12 EFI (64 Mio) ; slot actif : racine p5 ← noyau p4 |
| FIT stock | ≈ 14 Mio contenant `mt8189-skywalker-tarkin.dtb` et les overlays (tactile, claviers `cm1406`, rétroéclairage…) |
| SKU | `sku-id` 0x1005 (4101) ; configurations FIT `google,tarkin-sku4101/4103/4104/4106` |
| Wi-Fi/BT | MT7925 en PCIe (`14c3:7925`) derrière un pont `14c3:8189` ; périphérique USB `13d3:3602` probablement le Bluetooth (non confirmé) |
| Entrée | `cros_ec` (SPI), `gpio-keys`, pavé tactile `hid-over-i2c 04F3:31C6` ; pas de touchscreen détecté |
| Écran | Panneau interne EDID fabricant `CSW`, produit `0x143f`, modes 1920×1200 et 1600×1200 |
| Audio | Carte ALSA `mt8189_rt5650` ; la référence exacte du codec reste `[INCONNU]` |
| Nœuds DT vus | `mmc@11230000`, `mmc@11240000`, `ufshci` présent (eMMC actif), `edp-tx@11b70000`, `dp-tx@11b60000`, `pcie@112f0000`, `pwm` rétroéclairage, `/audio-codec`, `trackpad@2c`/`@15` |
| Outils ChromeOS | Présents en shell dev : `cgpt`, `futility`, `bsdtar`, `dtc`, `mkfs.ext4`, `chroot`, `curl`. Absents : `python3`, `git`, `dumpimage`, `mosys` |

Conséquence pratique de la dernière ligne : **sur la machine elle-même, seuls shell, `cgpt` et
`futility` sont disponibles** — nos outils Python se construisent/vérifient sur PC ou Mac, et la
signature se fait sur la machine en mode développeur.

GUID de types de partitions (documentation ChromiumOS « Disk format » et `vboot_reference`
`firmware/include/gpt.h`) `[DÉMONTRÉ]` :

| Type | GUID |
|---|---|
| ChromeOS kernel | `fe3a2a5d-4f32-41a7-b725-accc3285a309` |
| ChromeOS rootfs | `3cb8e202-3b7e-47dd-8a3c-7ff2a13cfcec` |
| Linux data | `ebd0a0a2-b9e5-4433-87c0-68b6b72699c7` |
| EFI System | `c12a7328-f81f-11d2-ba4b-00a0c93ec93b` |

Les attributs d'une partition noyau ChromeOS (même source) : priorité sur les bits 51:48,
essais restants sur 55:52, drapeau de boot réussi au bit 56.

## 4. Transposition vers macOS — verdicts par brique

| Brique de la méthode | Verdict | Motif |
|---|---|---|
| GPT ChromeOS de la clé (p1 kernel 64 Mio @8192, p2 data) | `REUTILISABLE` | GUID officiels + boot réel démontré ; depthcharge ne charge que la partition noyau |
| Enveloppe vboot `futility` + clés dev + `--flags 0` | `REUTILISABLE` (enveloppe) | Reste à prouver qu'un FIT non-Linux est accepté (`docs/BOOT_PROCESS.md` §4) `[THÉORIQUE]` |
| Réemballage du noyau stock | `INCOMPATIBLE` | Il n'existe aucun XNU stock pour MT8189 à réemballer ; notre payload est à construire (J2/J3) |
| Rootfs Linux + modules/firmware stock copiés | `INCOMPATIBLE` | Remplacés par `boot_args` + DT Apple + patchs (J2) ; les pilotes Linux ne servent pas XNU |
| Découpage en deux phases (préparer sous ChromeOS, compléter au premier boot) | `ADAPTABLE` | Le concept est sain ; la phase 2 macOS suppose un XNU qui tourne (inexistant) |
| Image CI `.img.xz` + sidecar SHA-256, vérifié avant flash | `REUTILISABLE` (pattern) | Notre builder produit l'image locale + `.sha256` (`tools/installer/mk_usb_image.py`) |
| Garde-fous (refus `mmcblk`, confirmation retapée, relecture) | `REUTILISABLE` (pattern) | Déjà la règle de ce dépôt (`AGENTS.md` §1 et §4, `tests/test_scripts_safety.py`) |
| Code du dépôt Arch | `INCOMPATIBLE` à copier | PolyForm Noncommercial : ce dépôt est MIT ; on réimplémente à partir des faits (§6) |
| `install-emmc.sh` (NixOS) | `NON VERIFIE` + hors périmètre | Écrit l'eMMC : interdit à nos outils par `AGENTS.md` §1 (§6) |

## 5. Chaîne cible pour MEDIATEK MAC, par phases

Alignée sur `docs/ROADMAP.md` (J1 → J4) :

* **Phase A — préparation (jalon J1), en trois étapes.**
  1. Sur PC/Mac : `tools/installer/mk_fit.py` assemble le FIT (payload stage0 + DTB Tarkin, hashes
     SHA-256 intégrés) ; `tools/installer/mk_usb_image.py` construit séparément l'image GPT de la
     clé (partition 1 réservée au blob signé, partition 2 aux données) et son sidecar SHA-256.
  2. **Sur le CM1406** (shell développeur ChromeOS — bash et `futility` uniquement, pas de
     python3) : `tools/installer/sign-kernel.sh` empaquette et signe le FIT
     (`futility vbutil_kernel --pack --vmlinuz <fit> --arch arm --flags 0`, clés dev), puis
     `--verify`. Dry-run par défaut, `--execute` explicite, aucun périphérique touché.
     `[NON VERIFIE sur matériel]` pour l'acceptation de notre payload non-Linux.
  3. Sur PC/Mac : `mk_usb_image.py --payload <blob signé>`, puis flash de la **clé USB externe**
     désignée par l'utilisateur (étape manuelle).
  `[EXPÉRIMENTAL]` : les constructeurs sont testés sur fixtures ; le payload stage0 est
  désormais compilé sur hôte (zig cc, `aarch64-freestanding` générique) mais **jamais exécuté**
  sur machine, et le DTB embarqué dans le kit de test est synthétique faute de DTB Tarkin extrait.
* **Phase B — mesure (J1).** Boot `Ctrl+U` du payload stage0, journal récupéré par UART ou
  pstore/ramoops (le fait §3 — survie au redémarrage à chaud — renforce ce canal). Critère go/no-go
  de la roadmap J1.
* **Phase C — XNU en console (J2 → J3).** Contrat `boot_args`, DT Apple, patchs EL1/EL2, AMFI/trust
  cache. C'est seulement un XNU qui imprime sa console qui rendra le mot « installateur » sensé.
* **Phase D — installation sur eMMC (J4, future et conditionnée).** Un environnement d'installation
  XNU écrirait l'eMMC comme tout installateur. **Aucun outil de ce dépôt ne le fera**
  (`AGENTS.md` §1.1) : cette phase serait une décision explicite du propriétaire, précédée d'un
  amendement d'`AGENTS.md`, et l'écriture serait l'œuvre du système installé lui-même — jamais de
  nos scripts de développement.

**Aujourd'hui** : phase A partiellement outillée et testée ; phases B–D inexistantes. Présenter
autre chose serait inventer un résultat (`AGENTS.md` §1.2).

## 6. Sécurité et licences

* Nos outils n'écrivent qu'un **fichier image** ordinaire (refus explicite des chemins `/dev/*`,
  `--force` explicite pour écraser). Flash et signature sont des étapes manuelles, sur clé USB
  externe uniquement. `tests/test_scripts_safety.py` fait échouer tout script capable d'écrire le
  firmware ou le stockage interne.
* Les dépôts Arch et Raye sont sous **PolyForm Noncommercial / MIT** selon le cas (§2) : les faits
  et la procédure sont cités ; le code n'est pas copié dans ce dépôt MIT. Le noyau Linux/ChromeOS
  étant GPL-2.0, on cite (`fichier:ligne`) sans copier (`AGENTS.md` §1.5).
* Aucun binaire Apple ne peut entrer dans ce dépôt (§1.3). Un éventuel assemblage d'installateur
  se ferait sur la machine du propriétaire, à partir de ses propres médias ; installer macOS hors
  matériel Apple est hors licence Apple — contexte de recherche assumé (`docs/FEASIBILITY.md`).

## 7. Prochaines étapes concrètes

1. Compiler stage0 avec un toolchain AArch64 (machine du propriétaire) → premier payload réel.
2. Construire l'image (phase A), signer l'enveloppe sur la machine (`futility`, clés dev,
   `--flags 0`), booter par `Ctrl+U`, récupérer le journal (phase B = fin de J1).
3. Trancher la question ouverte de `docs/BOOT_PROCESS.md` §4 : depthcharge accepte-t-il un FIT
   dont le « kernel » n'est pas un noyau Linux ?
4. Mettre à jour `docs/HARDWARE.md` et `hardware/compatibility.json` avec les faits du §3,
   **après** les avoir confirmés par nos propres mesures (J0/J1) — pas avant.

## 8. Ce que ce document ne prouve pas

* qu'un payload non-Linux (stage0, XNU) sera accepté par depthcharge ;
* que l'image construite par `mk_usb_image.py` boote (elle n'est pas signée) ;
* les faits du §3 sur **notre** exemplaire de CM1406 : ce sont des essais tiers, à reproduire.
