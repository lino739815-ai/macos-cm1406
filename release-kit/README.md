# release-kit — assets du test J1 (branche `main`)

Fichiers de la release `v0.1.0-j1-boottest`, committés sur demande pour être
téléchargeables depuis `main` (l'upload en assets de Release GitHub n'est pas
possible depuis l'environnement de développement — voir plus bas).

| Fichier | Taille | SHA-256 |
|---|---:|---|
| `cm1406-j1-usb.img.xz` | 45 Ko | voir `cm1406-j1-usb.img.sha256` |
| `kernel.bin` | 80 Ko | voir `kernel.bin.sha256` |
| `stage0.itb` | 6,7 Ko | voir `stage0.itb.sha256` |

## Utilisation

```sh
xz -d cm1406-j1-usb.img.xz          # -> cm1406-j1-usb.img (256 Mio, GPT ChromeOS)
sha256sum cm1406-j1-usb.img         # doit égaler cm1406-j1-usb.img.sha256
# flasher sur une CLE USB EXTERNE uniquement (jamais le disque interne), ex. :
sudo dd if=cm1406-j1-usb.img of=/dev/sdX bs=4M status=progress
```

CM1406 en mode développeur, clé insérée, Ctrl+U au boot. Protocole complet :
`docs/PROTOCOLE_TEST_USB.md`. L'image contient le blob vboot signé
(`kernel.bin`, clés dev publiques ChromeOS, `--flags 0`) du payload stage0 J1 —
**pas** macOS.

Statuts honnêtes : format et signatures `[DÉMONTRÉ]` (signatures body/preamble
re-vérifiées par OpenSSL CLI ; blob extrait de KERN-A identique octet pour octet) ;
acceptation par depthcharge `[THÉORIQUE]` tant que l'essai n'a pas été fait sur un
CM1406 réel. Régénération : `tools/installer/mk_fit.py` + `sign_offdevice.py` +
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
