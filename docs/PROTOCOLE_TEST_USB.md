# PROTOCOLE_TEST_USB — essai de boot J1 par un tiers (collègue)

> **Statut** : `DEVELOPMENT` — procédure d'essai du jalon J1 (`docs/ROADMAP.md`), phases A–B de
> `docs/INSTALLER_USB.md` §5. Remplir le journal de bord (§6) : sans lui, l'essai ne vaut rien.

---

## 1. But

Trancher, sur un vrai CM1406, deux questions dans l'ordre :

1. depthcharge accepte-t-il notre FIT dont le « kernel » est le payload non-Linux stage0
   (`docs/BOOT_PROCESS.md` §4) `[THÉORIQUE]` jusque-là ?
2. Que mesurent les registres lus par stage0 : `current_el` (V1), génération GIC (V2),
   `id_aa64mmfr0` granule 16 K côté CPU (V3), présence PAC/FlagM ?

Succès = un journal `MMAC1` complet récupéré et décodable par
`tools/diagnostics/journal.py --check`. Le bureau macOS n'est **pas** l'objet de cet essai.

## 2. Prérequis

| Élément | Détail |
|---|---|
| Machine | ASUS CM1406 (`google,tarkin`), mode développeur activable, **données sauvegardées** (l'essai ne touche pas à l'eMMC, mais un retour arrière propre suppose ChromeOS intact) |
| Clé USB | ≥ 8 Go, dédiée à l'essai (**tout son contenu sera effacé**), jamais l'eMMC ni un disque système |
| PC hôte | Python 3.11 (stdlib), outils du dépôt (`tools/installer/`) |
| Fichiers de la release | `stage0.itb` (FIT non signé), `usb-template.img.xz`, `SHA256SUMS` — vérifier les sommes **avant** tout flash |
| (Optionnel, recommandé) | DTB réel Tarkin extrait d'une image de recovery ChromeOS (`tools/device-tree/extract_dtb.py`) pour reconstruire un FIT complet (§3 étape 2) ; le DTB fourni dans la release est **synthétique** (structure minimale étiquetée) |

## 3. Procédure

### Étape 0 — Autoriser le boot USB signé dev sur le CM1406 (une fois, indispensable)

Dans le shell développeur du CM1406 (crosh → `shell`), régler les flags crossystem
**avant** le premier essai — sans eux, depthcharge refuse un noyau USB signé avec les
clés dev et affiche une erreur au lieu de démarrer le payload :

```sh
sudo crossystem dev_boot_signed_only=0
sudo crossystem dev_boot_usb=1        # si la variable est inconnue : dev_boot_external=1
crossystem dev_boot_usb dev_boot_signed_only   # doit afficher « 1 » puis « 0 »
```

C'est le réglage qu'applique l'installeur de `boot-nixos-on-cm1406`
(`tarkin_enable_usb_boot` dans son `install.sh`) sur cette même carte. Restauration en
fin d'essai : voir §6 / rollback (`dev_boot_usb=0 dev_boot_signed_only=1`).

### Méthode A (recommandée) — kernel ChromeOS stock re-signé, construit sur la machine

Le premier essai matériel de la méthode B (FIT stage0 sec) a été refusé par depthcharge
(« no valid image detected »). La voie qui boote sur cette carte — celle de
`boot-nixos-on-cm1406` — reprend le **noyau ChromeOS stock** de la machine, re-signé avec
les clés dev (`futility --repack --flags 0`, initramfs interne conservé), et l'interface
tourne dans un rootfs minimal sur la partition 2 de la clé. Outil :
`tools/installer/build-usb-on-device.sh` (avec son helper `mk_rootfs_image.py`,
à copier ensemble). Le livrable est **toujours un fichier `.img`** flashable,
construit sur la machine (le noyau stock qu'il contient doit venir de la
machine — c'est la méthode prouvée sur cette carte) :

1. Copier les **deux** fichiers dans Downloads du CM1406 (mode développeur).
2. Dry-run (ne touche à rien) : `sudo bash build-usb-on-device.sh` — relire le plan affiché.
3. Construire le `.img` :
   `sudo bash build-usb-on-device.sh --execute --image ./cm1406-shell.img`
   Le script vérifie les flags de l'étape 0 en lecture seule avant toute écriture
   (aucun script du repo ne les modifie automatiquement — règle de sécurité).
   L'image produite est vérifiée (noyau relu dans le `.img` : md5 +
   `futility --verify`) et son sha256 est affiché.
4. Flasher le `.img` sur une clé USB externe (≥ 8 Go), depuis le shell ChromeOS :
   `sudo dd if=cm1406-shell.img of=/dev/sdX bs=4M status=progress conv=fsync`
   (remplacer `sdX` par la clé, vérifiée avec `lsblk -o NAME,SIZE,MODEL,TRAN`) —
   ou depuis n'importe quel OS avec balenaEtcher/Rufus. Équivalent en une passe :
   `--execute --image ./cm1406-shell.img --device /dev/sdX`
   (taper le chemin exact de la clé pour confirmer l'effacement).
5. Éteindre, clé insérée, Ctrl+U. Un shell interactif démarre (`cm1406:~#`) :
   tapez vos commandes (`lsblk`, `df -h`, `dmesg`…) ; `installer` affiche l'écran
   J1 en menu (entrées 1-4 = stubs « fonction non implémentée », 5 = redémarrer) ;
   `reboot`/`poweroff` quittent. Ctrl+Alt+F2/F3 = shells supplémentaires.
   Journal de session : partition 2 de la clé, `/var/log/installer-boot.log`.
6. Installation (exactement comme `install.sh` de boot-nixos-on-cm1406,
   mais système minimaliste CM1406 Linux au lieu de NixOS) : sur Ctrl+Alt+F2,
   lancez `install-linux` (ou `install-linux --dry-run`). Le script suit le
   même déroulé : préflight (carte google,tarkin, boot USB), liste les disques
   USB et choisit la cible (la clé de boot par défaut, une 2e clé USB possible ;
   tout disque non-USB est refusé via sysfs), vérifie l'artefact système
   (`system.tar.gz` + sha256, copiés en RAM), sauvegarde le noyau signé,
   `pivot_root` si la cible est la clé de boot elle-même, GPT frais
   (cgpt : p1 KERN-A, p2 ROOT), formatage ext4, copie du noyau vérifiée
   (md5 + vbutil si présent), dépaquetage de l'artefact sur p2, bascule du
   marqueur, vérification, reboot proposé. Confirmation explicite requise
   (taper `INSTALLER`). Aucun disque interne n'est jamais touché (règle du
   dépôt, vérifiée par sysfs). Statut : `[EXPÉRIMENTAL]` (script + tests côté
   hôte ; procédure sur matériel réel — pivot, cgpt, formatage — à confirmer).

Le script ne fait qu'**lire** la partition kernel interne et copier
`/lib/modules` + `/lib/firmware` vers la clé ; seule la clé nommée est écrite
(+ flags crossystem, restaurables — rollback §6). Statut : méthode kernel-stock
`[DÉMONTRÉ — tiers]` ; notre rootfs/UI `[EXPÉRIMENTAL]` ; console texte après
switch_root `[THÉORIQUE]` tant que non essayée.

### Méthode C (PC quelconque, ex. Windows) — `.bat` → `.img`

La Méthode A reste la référence, mais le `.img` peut aussi se construire
depuis n'importe quel PC : double-clic sur `tools/windows/build.bat`
(Python 3 requis, internet + ≈ 10 Go libres la première fois). Le script
télécharge l'image officielle de restauration ChromeOS du CM1406 (board
`TARKIN`, serveurs Google, md5 vérifié), re-signe son noyau stock en Python
pur (équivalent `futility --repack --flags 0`), en extrait le shell
(dash + outils quand busybox est absent des images récentes),
modules et firmwares correspondants (lecteur ext4 pur Python), et produit
**`cm1406-shell.img`** (p1 noyau vérifié dans l'image + p2 rootfs ext2 écrit
en Python pur), à flasher ensuite (Etcher/Rufus/dd) puis Ctrl+U comme en
Méthode A. Détails et dépannage : `tools/windows/README.md`. Statut :
pipeline couvert par tests unitaires (repack croisé avec `sign_offdevice`,
ext4/ext2, bout-en-bout synthétique) ; le `.img` produit `[EXPÉRIMENTAL]`
tant qu'il n'a pas démarré sur un vrai CM1406. Le même build tourne aussi en
CI GitHub Actions (`.github/workflows/build-img.yml`) : l'asset
`cm1406-shell.img.xz` (55 071 804 octets) est publié sur la Release
`v0.1.0-j1-boottest` — pipeline complet vérifié côté hôte, boot matériel
toujours à confirmer.

### Méthode B (expérimentale — essai matériel négatif) — FIT stage0 sec

> ⚠️ Premier essai réel : depthcharge a répondu « no valid image detected ».
> Ne pas utiliser cette méthode pour booter ; conservée pour référence (payload
> bare-metal J1, si l'acceptation FIT de depthcharge est un jour comprise).

### Étape 1 — Préparer la clé sur le PC (revue par les yeux, pas à l'aveugle)

```sh
xz -dc usb-template.img.xz | sudo dd of=/dev/sdX bs=4M status=progress conv=fsync
sync
```

Remplacer `/dev/sdX` par le périphérique de **la clé USB uniquement** (vérifier avec
`lsblk -o NAME,SIZE,MODEL,TRAN` : `TRAN=usb`, taille cohérente). Ne jamais utiliser
`mmcblk0` ni un disque système. Alternative graphique : balenaEtcher / Device Recovery
Utility (image locale), même exigence de cible.

### Étape 2 — (Optionnel) FIT avec le vrai DTB

Si un DTB Tarkin réel a été extrait, reconstruire le FIT avec le payload compilé :

```sh
python3 tools/installer/mk_fit.py --payload stage0.bin --dtb tarkin.dtb --out stage0.itb
```

Sinon, garder le `stage0.itb` de la release (DTB synthétique) : stage0 journalisera les
registres CPU puis des champs `not-found` pour la partie DT — suffisant pour V1 et V3-CPU.

### Étape 3 — Signer **sur le CM1406** (shell développeur ChromeOS)

Copier `stage0.itb` et `tools/installer/sign-kernel.sh` sur la machine (Downloads), puis
dans crosh → `shell` :

```sh
bash sign-kernel.sh --fit ~/MyFiles/Downloads/stage0.itb --out /var/tmp/kernel.bin
# relire le plan affiché, puis seulement :
bash sign-kernel.sh --fit ~/MyFiles/Downloads/stage0.itb --out /var/tmp/kernel.bin --execute
```

Contrôles intégrés : clés dev présentes, taille ≤ 64 Mio, `vbutil_kernel --verify`.
Le script n'écrit que le fichier `--out` ; il refuse les chemins `/dev/*`.

### Étape 3bis — (Alternative) signer **hors appareil**, sur le PC

`tools/installer/sign_offdevice.py` réimplémente en Python (stdlib uniquement) le
sous-ensemble de `futility vbutil_kernel --pack` nécessaire ici, à partir des clés dev
**publiques** de ChromeOS (`/usr/share/vboot/devkeys/` sur un Chromebook, ou le dépôt
`coreboot/vboot` → `tests/devkeys/`) :

```sh
python3 tools/installer/sign_offdevice.py \
  --fit stage0.itb \
  --keyblock /chemin/kernel.keyblock \
  --signprivate /chemin/kernel_data_key.vbprivk \
  --out kernel.bin            # ajoute --force pour écraser
```

Le blob produit (keyblock 1208 o + preamble paddé à 64 Kio + body 16 Kio pour le FIT
stage0 de la release) est auto-vérifié avant écriture ; il a été contre-vérifié avec le
CLI OpenSSL (`openssl dgst -sha256 -verify`, body et preamble : `Verified OK`).
C'est la même enveloppe que `futility` produit (`--flags 0`, padding 65536).
Reste **[THÉORIQUE]** : que depthcharge accepte notre entrée FIT non-Linux — seul l'essai
sur le CM1406 le tranchera (étape 5). Les clés dev ne sont jamais committées ni embarquées ;
elles sont fournies par chemin au moment de l'exécution.

### Étape 4 — Recomposer l'image avec le blob signé, sur le PC

```sh
python3 tools/installer/mk_usb_image.py --out usb.img --size-mib 14336 --payload kernel.bin
# puis reflasher usb.img sur la clé USB (étape 1, même prudence de cible)
```

### Étape 5 — Booter

1. Mode développeur ChromeOS actif ; drapeaux USB boot : suivre `docs/BOOT_PROCESS.md`
   §2/§6 (étapes manuelles, jamais automatisées par nos scripts).
2. Clé insérée, redémarrer. À l'écran de vérification : `Ctrl+U` (ou « Boot from external
   disk »).
3. Issues possibles :
   - **Le payload tourne** : il journalise puis redémarre la machine (PSCI). Récupération §4.
   - **Écran noir / logo figé** : ne pas insister. Redémarrer sous ChromeOS (retirer la clé),
     relever les drapeaux (`crossystem dev_boot_usb dev_boot_signed_only`), noter l'heure et
     les LED dans le journal de bord. Un appui long sur Power efface le pstore : après un
     échec, **ne pas** l'utiliser avant d'avoir relevé le journal (§4).

### Étape 6 — Retour arrière (obligatoire, en fin d'essai)

```sh
crossystem dev_boot_usb=0 dev_boot_signed_only=1
```

Puis, si nécessaire, sortie du mode développeur (powerwash). Aucun essai ne se termine
sans cette étape.

## 4. Récupérer le journal

Par ordre de préférence (détail : `tools/diagnostics/README.md` §3) :

1. **pstore** : après le redémarrage provoqué par le payload, ChromeOS repart ; dans le
    shell dev : `ls /sys/fs/pstore/` puis `cat /sys/fs/pstore/console-ramoops-0`. La zone
    survit au redémarrage à chaud ; un appui long sur Power l'efface.
2. **UART** : connecteur de debug Servo/CCD, 115200 8N1.

Décodage :

```sh
python3 tools/diagnostics/journal.py --check captured.mmac1
# ou, pour le détail complet + verdicts V1-V4 et PAC/FlagM :
python3 tools/diagnostics/journal.py captured.mmac1
```

## 5. Critères de lecture

| Observation dans le journal | Conclusion |
|---|---|
| `current_el=2` | V1 favorable : shim EL2 possible |
| `current_el=1` | V1 partiel : patchs EL1 seulement |
| `irq_controller=arm,gic-v3` | V2 : code de routage GICv3 à écrire |
| `id_aa64mmfr0` bits [23:20] ≠ `0b0000` | V3 (CPU) : granule 16 K supporté — suffisance DMA **non** prouvée |
| `log_overflow=1` | journal tronqué : canal suivant plus large (UART) |
| Pas de journal du tout | échec d'acceptation ou de boot : relever §6 et revenir |

## 6. Journal de bord de l'essai (à remplir et retourner)

```
date/heure            :
machine (sku, révision si connues — masquer tout identifiant personnel) :
commit / version du kit testé :
hash SHA-256 de stage0.itb et du kernel.bin signé :
drapeaux crossystem avant/après :
canal de récupération (pstore / UART) :
sortie brute du journal (fichier joint, identifiants masqués) :
résultat journal.py --check (verdicts V1-V4, PAC, FlagM) :
retour arrière effectué (oui/non) :
observations libres (écran, délais, LED, bruits) :
```

## 7. Sécurité

* La clé USB visée est **externe et dédiée** ; tout autre périphérique est hors limites.
* Aucune écriture firmware/SPI/eMMC n'est demandée ni autorisée par ce protocole
  (`AGENTS.md` §1.1).
* Les rapports partagés ne doivent contenir ni numéro de série, ni adresse MAC, ni UUID
  de partition (`AGENTS.md` §4).
