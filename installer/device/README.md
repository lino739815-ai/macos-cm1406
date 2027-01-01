# installer/device — installateur sur l'appareil (VT2 / Linux live)

Contenu de l'archive `cm1406-device-installer.tar.gz` produite par le build
hôte (`./install.sh`, embarquée aussi dans la partition CM1406DATA de la clé) :

| Fichier | Rôle |
|---|---|
| `cm1406-device-install.sh` | Script principal : identification de l'appareil, détection source/cible, plan, confirmations, écriture |
| `write_table.py` | Écrit GPT (KERN-A + CM1406DATA) + FIT, GPT commité en dernier, vérification SHA-256 |
| `payload.fit` | Image FIT depthcharge (stage0 sonde, ou stage0+bundle macOS si build `--with-mac-bundle`) |
| `CM1406_INSTALLER_ROOT` | Marqueur de racine source |
| `MACOS_BUNDLE_PRESENT` | Présent seulement si le payload contient le bundle XNU (saut EL1 activé) — sinon l'écriture interne est refusée |
| `SHA256SUMS` | SHA-256 du payload, vérifié avant toute écriture |

Usage complet (VT2 ChromeOS, hôte Linux, rédaction du bundle, récupération) :
[`docs/INSTALLER_DEVICE.md`](../../docs/INSTALLER_DEVICE.md).

Raccourci : dézippe l'archive sur la machine, puis

```sh
sudo sh cm1406-device-install.sh            # dry-run : le plan, rien d'écrit
sudo sh cm1406-device-install.sh --execute  # écriture (confirmations exigées)
```
