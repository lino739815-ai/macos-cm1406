# hardware/usb — USB-C, USB-A, xHCI/DWC3

**Statut : `RESEARCH`.**

## Matériel déclaré

| Port | Type | Confiance |
|---|---|---|
| 2× USB-C | dont un dual-role (charge/données) | déclaré — à vérifier |
| 1× USB-A | hôte | déclaré — à vérifier |
| Capacité SoC | 2× USB 3.2 Gen1 + 3× USB 2.0, DRD | `DÉMONTRÉ` (fiche SoC) |

## Ce qu'il faut déterminer avant tout code

1. le ou les contrôleurs réellement présents (`xhci` ? `dwc3` ? les deux ?) ;
2. leur mode (hôte pur, ou dual-role avec un contrôleur Type-C) ;
3. la présence d'un `role-switch`/mux (souvent décrit dans le DT) ;
4. le comportement DMA avec des pages de 16 Kio.

## Intérêt : c'est la voie de démarrage la plus courte

Si le contrôleur est **xHCI standard**, le pont de Pectin
(`drivers/usb/apple_usb*.cpp`, `docs/apple-usb.md`) est le seul composant du projet
d'origine qui pourrait être **ADAPTABLE** sans réécriture complète, parce qu'il présente un
contrôleur non-Apple au pilote `AppleUSBXHCIPCI` d'Apple.

Statut de cette hypothèse : **`NON VERIFIE`** — elle dépend entièrement du DT.

## Prochaine mesure

`lsusb`/`lspci -nn`, nœuds `usb@...` du DT, `dmesg | grep -i xhci`. Puis test de lecture
d'un secteur de la clé USB depuis stage0 (phase ultérieure, `NOT STARTED`).
