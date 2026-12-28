# release-kit — assets du test J1 (branche `main`)

Fichiers de la release `v0.1.0-j1-boottest`, committés sur demande pour être
téléchargeables depuis `main` (l'upload en assets de Release GitHub n'est pas
possible depuis l'environnement de développement — voir plus bas).

> ⚠️ **Ne pas utiliser les assets ci-dessous pour booter** : ce sont les images
> FIT stage0, refusées par depthcharge au premier essai matériel
> (« no valid image detected »). La méthode qui boote reprend le noyau
> ChromeOS **stock** de la machine re-signé sur place :
> `tools/installer/build-usb-on-device.sh` (voir `docs/PROTOCOLE_TEST_USB.md`
> méthode A). Assets conservés pour référence/historique uniquement.

| Fichier | Taille | SHA-256 |
|---|---:|---|
| `cm1406-j1-usb.img.xz` | ~50 Ko | voir `cm1406-j1-usb.img.sha256` |
| `kernel.bin` | ~92 Ko | voir `kernel.bin.sha256` |
| `stage0.itb` | ~20 Ko | voir `stage0.itb.sha256` |

L'ancien payload (stage0 + shell d'interface d'installation J1, fonctions absentes)
affichait l'écran « INSTALLER CM1406 » sur le framebuffer simplefb décrit dans le
FDT quand depthcharge en passe un ; sinon le même texte part dans le journal
(clés `ui_*`). Ce n'est **pas** macOS.

## Utilisation

**Étape 0 — flags crossystem sur le CM1406 (indispensable, une fois)** —
sans eux, depthcharge refuse un noyau USB signé dev (écran d'erreur) :

```sh
sudo crossystem dev_boot_signed_only=0
sudo crossystem dev_boot_usb=1        # si inconnu : dev_boot_external=1
crossystem dev_boot_usb dev_boot_signed_only   # doit afficher « 1 » puis « 0 »
```

```sh
xz -d cm1406-j1-usb.img.xz          # -> cm1406-j1-usb.img (256 Mio, GPT ChromeOS)
sha256sum cm1406-j1-usb.img         # doit égaler cm1406-j1-usb.img.sha256
# flasher sur une CLE USB EXTERNE uniquement (jamais le disque interne), ex. :
sudo dd if=cm1406-j1-usb.img of=/dev/sdX bs=4M status=progress
```

CM1406 en mode développeur, clé insérée, Ctrl+U au boot. Protocole complet :
`docs/PROTOCOLE_TEST_USB.md`.

Statuts honnêtes : format et signatures `[DÉMONTRÉ]` (signatures body/preamble
re-vérifiées par OpenSSL CLI ; blob extrait de KERN-A identique octet pour octet) ;
acceptation par depthcharge `[THÉORIQUE]` tant que l'essai n'a pas été fait sur un
CM1406 réel avec les flags ci-dessus ; affichage simplefb `[THÉORIQUE]` tant qu'un
nœud framebuffer passé par depthcharge n'a pas été observé dans le journal.
Régénération : `tools/installer/mk_fit.py` + `sign_offdevice.py` +
`mk_usb_image.py` (voir `docs/PROTOCOLE_TEST_USB.md` §3bis).

## Assets de la Release GitHub

Pour aussi attacher ces fichiers à la release `v0.1.0-j1-boottest` (depuis un
réseau normal, le sandbox de dev ne peut pas joindre `uploads.github.com`) :

```sh
gh release upload v0.1.0-j1-boottest \
  release-kit/cm1406-j1-usb.img.xz release-kit/cm1406-j1-usb.img.sha256 \
  release-kit/kernel.bin release-kit/kernel.bin.sha256 \
  release-kit/stage0.itb release-kit/stage0.itb.sha256
```
