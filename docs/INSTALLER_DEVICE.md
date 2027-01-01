# INSTALLER_DEVICE — installateur sur l'appareil (VT2) et installation interne

> Patron d'usage inspiré de [`astra-cm1406`](https://github.com/lino739815-ai/astra-cm1406)
> et [`boot-arch-linux-on-CM1406`](https://github.com/codebutnotnerd/boot-arch-linux-on-CM1406-asus-without-using-ssh)
> (installateur lancé **depuis VT2 sous ChromeOS**, sans SSH ni second PC :
> préflight de l'appareil, dry-run, retype du périphérique), et de
> [`permux`](https://github.com/permuxlinux/permux) (installation sur le
> stockage interne en gardant le firmware Google, slots écrits en dernier).
> Réimplémentation originale pour macOS : aucun code de ces projets n'est
> repris ici (licences distinctes), seuls les patrons d'usage le sont.

## Mode tout-automatique (`sudo bash install.sh`)

Sur un hôte Linux — ou VT2 si `python3`+`pip`+réseau y sont disponibles —
**une seule commande fait tout** :

```sh
sudo bash install.sh
# avec le bundle macOS téléchargé ensuite sur l'appareil :
sudo bash install.sh --with-mac-bundle <kernelcache> <adt> <boot_args>
```

Dépendances (selon la distro) → tests → build → **détection automatique de
la clé USB** (`installer/tools/detect_usb.sh` : seuls les disques USB
amovibles sont candidats, les internes sont exclus par construction) →
flash après confirmation du **nom** de la clé (une seule détectée) ou saisie
du **chemin exact** (plusieurs). Aucune clé : message + liste. Entrée non
interactive (CI) : flash sauté proprement, build conservé. L'option manuelle
`--flash /dev/sdX` (confirmation `FLASHER`) reste disponible.

## Vue d'ensemble — trois moments

| Moment | Où | Quoi |
|---|---|---|
| **A. Préparation** | PC Linux hôte (ou VT2 si python3+pip+réseau) | `./install.sh [--with-mac-bundle KC ADT BA] [--flash /dev/sdX]` construit l'image USB **et** l'archive `cm1406-device-installer.tar.gz` |
| **B. Installation** | **Sur le CM1406**, VT2 ChromeOS (`Ctrl+Alt+Refresh`, login `chronos`) ou Linux live | `cm1406-device-install.sh` : identification, détection clé/eMMC, plan, confirmations tapées, écriture GPT+FIT sur l'eMMC interne |
| **C. Boot** | CM1406, depthcharge | `Ctrl+D` = payload interne (notre installation), `Ctrl+U` = clé USB de secours (même payload, chemin de repli) ; journal UART = verdict |

⚠️ **Avertissement central** : l'étape B **efface tout l'eMMC** (GPT ChromeOS
remplacé). C'est volontaire et gardé (§3), mais **prépare une clé de recovery
ChromeOS officielle avant** (`Ctrl+R` permet de réinstaller ChromeOS depuis
cette clé). Sans elle, une erreur = machine sans système.

## 1. Préparer côté hôte (le bundle macOS est requis pour écrire l'interne)

L'installateur appareil refuse d'écrire sans **bundle macOS** : la sonde seule
ne doit jamais effacer ChromeOS pour rien. Le bundle (kernelcache macOS 27
patche VMAPPLE + ADT + boot_args) se construit côté hôte — voir
[`BOOT_PROCESS.md`](BOOT_PROCESS.md) pour l'extraction du kernelcache depuis
un IPSW **fourni par toi** (jamais dans Git) et le patch
(`macos/cm1406/xnu/patch_xnu_cm1406.py --execute --out …`) :

```sh
./install.sh --with-mac-bundle /chemin/kernelcache.patched /chemin/adt.bin /chemin/boot_args.bin
# ============= ou directement --flash sur ta clé externe =============
./install.sh --with-mac-bundle KC ADT BA --flash /dev/sdX
```

Résultat dans `build/` :
- `cm1406-usb.img` — clé bootable (KERN-A = FIT stage0+bundle, CM1406DATA =
  archive installateur) ;
- `cm1406-device-installer.tar.gz` — l'installateur autonome à copier sur la
  machine (clé USB en FAT classique, téléchargement ChromeOS, …).

Sans `--with-mac-bundle`, l'image est la **sonde** habituelle et l'archive
installateur porte le marqueur absent : l'étape B refusera l'écriture interne
(protection contre l'effacement de ChromeOS au profit d'une simple sonde).

## 2. Sur l'appareil (VT2, sans SSH ni second PC)

1. Mode développeur ChromeOS activé (⚠️ **sauvegarde tout avant** : le dev
   mode powerwash l'eMMC), flags USB posés (`docs/INSTALL_USB.md` §« Sur la
   machine »), clé de recovery ChromeOS préparée et gardée sous la main.
2. Ouvre **VT2** (`Ctrl+Alt+VRefresh` — sur clavier FR la touche est
   « ⟳ ») : `Ctrl+Alt+Refresh`, login `chronos`.
   (Alternative : crosh `Ctrl+Alt+T` → `shell`.)
3. Récupère l'installateur sur la machine, par exemple depuis la clé
   (partition CM1406DATA = blob tar) ou depuis ton téléchargement :
   ```sh
   # si l'archive est sur la clé (déjà en place via --flash) ou dans Téléchargements :
   tar -xzf cm1406-device-installer.tar.gz
   cd cm1406-device-installer
   sudo sh cm1406-device-install.sh            # dry-run : le plan, RIEN n'est écrit
   ```
   Prérequis sur la machine : `python3` (écriture GPT) + `sha256sum`/`df`
   (outils standards du shell dev). Python absent → reviens au mode hôte
   (étape A sur un PC Linux) et repars de l'archive produite.
4. Lis le plan : identification du modèle (refus si ce n'est pas un
   CM1406/Tarkin), source et son SHA-256 vérifié, candidats eMMC, layout qui
   sera écrit.
5. Si le plan est bon :
   ```sh
   sudo sh cm1406-device-install.sh --execute
   ```
   Trois gardes avant la moindre écriture :
   - le **bundle macOS doit être présent** dans la source (marqueur du build
     `--with-mac-bundle`) — sinon refus ;
   - la **cible ne doit pas être le périphérique source** (jamais effacer la
     clé qu'on vient de lancer) ;
   - deux **confirmations tapées** : le nom exact du périphérique cible
     (ex. `mmcblk0`), puis la phrase complète
     `EFFACE-CHROMEOS-ET-INSTALLE-MACOS`.
6. Écriture (~secondes) : FIT dans KERN-A + blob dans CM1406DATA, GPT de
   secours, **GPT primaire en dernier** (point de commit : une interruption
   avant laisse l'ancien GPT intact), fsync, relecture SHA-256 du FIT.
   **Ne débranche rien, ne coupe pas l'alimentation pendant l'écriture.**
7. Éteins complètement, retire la clé si besoin, rallume :
   `Ctrl+D` → payload interne ; `Ctrl+U` → clé USB de secours.

## 3. Ce qui est écrit sur l'eMMC

| Partition | Contenu |
|---|---|
| KERN-A (LBA 8192, 128 Mio) | FIT depthcharge : stage0 + bundle XNU (saut EL1 autorisé) |
| CM1406DATA (reste du disque) | archive de l'installateur (journaux, stage3/firstboot à venir) |

Le firmware (coreboot/TF-A/depthcharge) n'est **jamais** touché ; la NOR SPI
du BIOS est hors de portée de l'installateur. Au premier boot réussi, les
services stage3 (`installer/stage3/`) prennent le relais côté macOS.

## 4. Télécharger macOS sur l'appareil (`--download-macos`, Wi-Fi)

Pour que tout se fasse **sur la machine** (clé ou VT2), l'installateur peut
télécharger l'IPSW macOS, en extraire le kernelcache, appliquer les
correctifs et reconstruire le bundle :

```sh
sudo sh cm1406-device-install.sh --download-macos --ipsw-url <URL-IPSW> [--execute]
```

1. **Réseau/Wi-Fi** : si l'URL n'est pas joignable, l'installateur propose les
   réseaux visibles (via `nmcli` quand il existe, mot de passe masqué) ;
   sous ChromeOS, connecte le Wi-Fi par l'icône réseau (bas-droite) **avant**
   VT2 — VT2 n'a pas de GUI Wi-Fi propre — puis relance. Les URL `file://`
   (IPSW déjà local) sautent le contrôle réseau.
2. **URL de l'IPSW** (trois voies) : `--ipsw-url`, variable
   `CM1406_IPSW_URL`, ou fichier `ipsw-url.txt` à côté de l'installateur
   (l'hôte peut l'y écrire via l'environnement de build). Récupère l'URL
   `UniversalMac_*_Restore.ipsw` sur <https://ipsw.me> ou mesu.apple.com.
   Vérification optionnelle : `CM1406_IPSW_SHA256=<sha>` compare l'IPSW
   téléchargé avant extraction. Téléchargement resumable (`curl -C -`).
3. **Extraction** : le kernelcache est cherché au niveau ZIP de l'IPSW
   (`extract_ipsw.py`). Limite v1 : les IPSW où le kernelcache n'existe
   qu'à l'intérieur des images `.dmg` scellées chiffrées sont refusés avec
   un message explicite — dans ce cas, extraction sur l'hôte et
   `--with-mac-bundle` classique.
4. **Correctifs sur l'appareil** : `patch_xnu_cm1406.py` (inclus dans
   l'archive) patche le kernelcache extrait (HVC→SMC, vmaddr→phys_base) —
   même code que sur l'hôte, rapport JSON à l'appui.
5. **Reconstruction** : si `adt.bin` + `boot_args.bin` sont présents dans le
   dossier de l'installateur (générés sur l'hôte avec les outils du dépôt,
   à copier sur la clé), l'appareil reconstruit lui-même `payload.fit`
   (stage0 embarqué + bundle, saut EL1), met à jour `SHA256SUMS` et pose le
   marqueur `MACOS_BUNDLE_PRESENT` — l'écriture eMMC (§2) devient alors
   autorisée dans la même session. Sinon, le payload de l'hôte est inchangé
   et l'installateur le dit clairement.

## 5. Limites honnêtes de l'installateur v1

- **Le boot XNU sur MT8189 n'est pas encore démontré sur matériel réel**
  (verrous V1–V4, `docs/FEASIBILITY.md`). L'installateur écrit le payload
  bootable ; si le saut EL1 échoue, la machine retombe sur la sonde/erreur —
  d'où la clé USB de secours et la recovery à préparer **avant**.
- L'installateur écrit le **payload de boot** (kernelcache patche + nos
  pilotes/bundle). La restauration système macOS complète (volume APFS,
  dyld cache, apps depuis un IPSW) n'est **pas** automatisée dans v1 :
  c'est le chantier suivant (stage2/stage3 étoffés), pas un oubli silencieux.
- « Boot dans un installateur interactif graphique » (un Linux live complet
  démarré depuis la clé, façon boot-arch qui re-signe un noyau ChromeOS dans
  le FIT) est la **roadmap** du mode C : aujourd'hui, `Ctrl+U` charge la
  sonde stage0 (journal UART), et l'installation se fait depuis VT2 (mode B),
  ce qui couvre déjà le besoin « sans second PC ».
- GPU/Metal restent `BLOCKED` : l'écran macOS installé sera le framebuffer
  linéaire de `macos/graphics/`, sans accélération.

## 6. Sécurité — résumé des gardes

Dry-run par défaut · refus si modèle ≠ Tarkin · refus si source corrompue
(SHA-256) · refus sans bundle · refus cible = source · retype du nom de
cible · phrase de confirmation complète · jeton exigé aussi par le helper
Python · GPT commité en dernier · relecture vérifiée. Aucune écriture ne
part sans que les cinq premières lignes du plan aient été sous tes yeux.
