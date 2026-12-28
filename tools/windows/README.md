# Builder Windows / tout-PC — `.bat` → `.img`

Double-cliquez sur **`build.bat`** : le script télécharge l'image officielle
de restauration ChromeOS pour ASUS CM14 (**CM1406**, board `tarkin`) depuis
les serveurs Google, en extrait le **noyau ChromeOS stock**, le re-signe avec
les clés dev publiques (équivalent Python pur de
`futility vbutil_kernel --repack --flags 0`), récupère dans la même image
`busybox`, les modules du noyau et les firmwares, puis assemble
**`cm1406-shell.img`** : une image disque GPT complète, prête à flasher —
p1 = noyau stock re-signé (relu et vérifié dans l'image finale), p2 = racine
Linux minimale avec **shell interactif** (`cm1406:~#`).

Aucun outil spécial à installer : uniquement **Python 3** (le `.bat` le
détecte ; sinon il affiche le lien d'installation).

## Prérequis

- Un PC avec **internet** (téléchargement ≈ 3 Go la première fois).
- **≈ 10 Go d'espace disque libre** pendant le build (zip + `.bin` de
  restauration) — nettoyés automatiquement après, sauf `--keep`.
- Python 3.8+ (`py` ou `python` dans le PATH).

## Utilisation

1. Double-clic sur `build.bat` (ou en ligne de commande :
   `python build_img.py [--out autre.img] [--keep] [--recovery fichier.bin] [--force]`).
2. À la fin : `cm1406-shell.img` est dans ce dossier, avec son **sha256**
   affiché et le noyau vérifié à l'intérieur de l'image.
3. Flashez-le sur une clé USB ≥ 8 Go : **balenaEtcher** ou **Rufus**
   (Windows), ou `sudo dd if=cm1406-shell.img of=/dev/sdX bs=4M` (Linux).
4. Sur le CM1406 : étape 0 manuelle
   (`sudo crossystem dev_boot_usb=1 dev_boot_signed_only=0` — voir
   `docs/PROTOCOLE_TEST_USB.md`), éteindre, clé branchée, **Ctrl+U**.
   Un shell interactif démarre : tapez vos commandes (`dmesg`, `lsblk`,
   `modprobe …`), `installer` affiche l'écran menu J1.
5. Si l'écran reste noir : le journal de boot est dans la partition
   `INSTALLER` de la clé, fichier `/var/log/installer-boot.log`.

## Dépannage

| Symptôme | Cause / remède |
|---|---|
| « Python introuvable » | Installez Python 3 (lien affiché par le `.bat`). |
| Échec de téléchargement / md5 | Relancez ; si le md5 échoue encore, supprimez le dossier `cm1406-work\` et relancez. |
| « aucun noyau stock valide » | L'image de recovery a changé de format ; utilisez la méthode sur la machine (`tools/installer/build-usb-on-device.sh`) et signalez-le. |
| Espace disque insuffisant | Libérez ≈ 10 Go ou déplacez le dossier `cm1406-work` (option `--workdir`). |

## Notes techniques / légal

- Tout vient de l'image de restauration **téléchargée chez Google au moment
  du build** : rien de Google/Chromium n'est fourni ni committé ici.
- Les clés ChromeOS « dev » (`kernel.keyblock`, `kernel_data_key.vbprivk`)
  sont les clés de test **publiques** upstream (vboot), téléchargées depuis
  GitHub au build ; ce sont les mêmes que celles présentes sur tout
  Chromebook en mode développeur.
- Le rootfs p2 est écrit par un writer **ext2 pur Python** (`extfs.py`) —
  pas de `mkfs` sous Windows ; la lecture du rootfs recovery est aussi en
  Python pur (ext4 : extents, répertoires indexés dx, liens symboliques).
- Statut : `[EXPÉRIMENTAL]` tant que le `.img` produit par cette voie n'a
  pas démarré sur un vrai CM1406 (méthode noyau-stock `[DÉMONTRÉ — tiers]`,
  notre repack Python et notre ext2 `[THÉORIQUE]` jusqu'à l'essai). La voie
  « sur la machine » (`build-usb-on-device.sh`) reste la référence.
- Devs : `_texts.py` est **généré** depuis les heredocs du builder sur
  machine ; un test échoue si les deux divergent (régénérez le fichier
  quand le builder change).
