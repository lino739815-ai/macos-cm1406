# hardware/wifi — MediaTek MT7925

**Statut : `BLOCKED`.**

## Pourquoi `BLOCKED` et non `RESEARCH`

Ce n'est pas un manque d'information : c'est un **manque de pilote**.

| Élément | Valeur | Confiance |
|---|---|---|
| Puce | MediaTek **MT7925** (Wi-Fi 7, Bluetooth) | déclaré |
| Bus | PCIe ou SDIO selon câblage | `INCONNU` (à lire dans le DT) |
| Pilote Linux | `drivers/net/wireless/mediatek/mt76/mt7925` | `DÉMONTRÉ` |
| Pilote macOS | **aucun** | `DÉMONTRÉ` |
| Pilote macOS le plus proche | `AnxWiFi80211` (Anathema) : Intel AX2xx, **MT7921/MT7922**, Qualcomm, RTL8852CE | `DÉMONTRÉ` |

Points bloquants cumulés :

1. macOS n'a **aucun** pilote 802.11 générique : il faut écrire une couche `io80211` ;
2. MT7925 est une **autre génération** que MT7921/MT7922 (MAC/PHY, API firmware) : le
   pilote d'Anathema n'est pas transposable, seulement inspirant ;
3. le firmware MT7925 est distribué sous licence MediaTek : à vérifier avant toute
   redistribution ;
4. sur ARM64, le pilote devrait être **compilé dans le kernelcache** (AMFI actif).

## Contournements honnêtes

| Option | Statut |
|---|---|
| Adaptateur Ethernet USB (ASIX/RTL8153) | pistes de pilotes existantes côté Anathema ; `RESEARCH` |
| Clé Wi-Fi USB d'un chip déjà supporté par un pilote macOS ouvert | `RESEARCH` |
| Ne pas avoir de réseau | acceptable pour les phases de mesure |

## Ce qu'on ne fera pas

Prétendre que « mt76 existe donc macOS peut » : c'est un pilote **Linux**.
