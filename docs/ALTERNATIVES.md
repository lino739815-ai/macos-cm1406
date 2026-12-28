# ALTERNATIVES — « je veux macOS », sans se mentir

> **Hors périmètre de recherche, assumé.** Ce document ne décrit pas un portage : il répond à
> la seule question qui compte si l'objectif est d'**utiliser** macOS, pas d'étudier sa
> plateforme.
>
> **Statut : `RESEARCH`** (document d'orientation, aucune dépendance au reste du dépôt).

## 1. Le constat, en trois lignes

Le CM1406 ne peut pas être la cible :

1. **GPU** : macOS ARM64 dessine son bureau via Metal ; il n'existe aucun pilote Metal pour
   Mali, et l'ISA n'est pas documentée. C'est un mur, pas un retard.
2. **Noyau** : même le démarrage de XNU sur MT8189 n'est pas démontré (EL2, GICv3, DMA 16 Kio).
3. **Pilotes** : eMMC, Wi-Fi MT7925, clavier EC, pavé I²C-HID : rien n'existe.

Détail et sources : `docs/FEASIBILITY.md`. Conclusion : **non**, et ce n'est pas une question
d'effort.

## 2. Les voies réalistes, classées

| Voie | Ce que tu obtiens | Effort | Coût indicatif | Risque |
|---|---|---|---|---|
| **A. Mac distant** (Chrome Remote Desktop / client VNC vers un Mac) | le vrai macOS, à distance, sur l'écran du Chromebook | 30 min | 0 € si un Mac est déjà accessible | aucun matériel ; dépend du réseau |
| **B. Mac mini M1 d'occasion** | un vrai Mac, tout fonctionne (Metal, Wi-Fi, veille, App Store) | 1 h de configuration | le plus bas du marché pour un Mac complet | aucun |
| **C. Hackintosh x86** (OpenCore sur un mini-PC/PC fixe bien choisi) | macOS natif sur du matériel non-Apple | 1–3 jours, beaucoup de lecture | variable | licence, mises à jour, plafond de version |
| **D. Anathema (beta)** sur un PC x86 | macOS 27 expérimental, sans support | 1 h, mais aléatoire | 0 € | instable, sécurité affaiblie, pas de Wi-Fi interne fiable |
| **E. Émuler macOS sur le Chromebook** | rien d'utilisable | — | — | **à écarter** : émulation x86 par QEMU/TCG sur un A55/A78 = inutilisable ; ARM64 impossible (pas de plateforme Apple) |

## 3. Voie C — conditions matérielles (le seul « achat » à considérer)

Un Hackintosh ne fonctionne bien que sur un matériel choisi. Les critères stables :

* **CPU Intel** avec iGPU (les générations avec `UHD 630` sont les plus documentées) ou
  **GPU AMD** d'une famille supportée par les pilotes macOS ;
* **GPU NVIDIA récent : à éviter** (pas de pilote depuis longtemps) ;
* **carte Wi-Fi** : une puce Broadcom supportée, ou accepter l'Ethernet (les puces Intel
  récentes demandent des pilotes tiers) ;
* **carte mère** avec ACPI propre, pas de RAID propriétaire (« Intel RST »), Secure Boot
  désactivable, Above 4G/Resizable BAR désactivables ;
* stockage dédié (disque séparé), jamais celui de Windows.

⚠️ **Plafond de version** : Apple a engagé la sortie du x86. Un Hackintosh plafonne à la
**dernière version de macOS supportant les Mac Intel** — vérifie ce plafond *avant* d'acheter,
car il peut tomber pendant la durée de vie de la machine.

⚠️ **Licence** : le contrat macOS restreint l'usage au **matériel de marque Apple**. Le
Hackintosh est une violation de cette licence : techniquement faisable, juridiquement non.
C'est ton choix et ta responsabilité, pas une recommandation de ce projet.

## 4. Voie A — pourquoi c'est souvent la bonne réponse

Si un Mac existe déjà dans ton entourage (ou au travail) :

* un client **Chrome Remote Desktop** ou un client VNC suffit depuis ChromeOS ;
* tu utilises le **vrai** macOS, avec Metal, iCloud, l'App Store, les mises à jour ;
* aucune modification du Chromebook, aucun risque, réversible en fermant un onglet.

C'est la seule option qui satisfait l'envie (« macOS sur mon Chromebook ») sans mentir sur
ce qu'elle est (un affichage distant, pas un portage).

## 5. Et la recherche sur le CM1406 ?

Elle reste valable comme recherche, à condition d'accepter qu'elle **ne produira pas** de
macOS utilisable. Les prochaines étapes sans risque sont dans `docs/ROADMAP.md` (J0/J1) :

```sh
bash tools/hardware-info/collect.sh --out ~/inv.txt      # lecture seule
python3 tools/device-tree/extract_dtb.py <image ChromeOS> --out dtb/
python3 tools/device-tree/dts_scan.py dtb/dtb-XXXXXXXX.dtb
```

Ces trois commandes répondent — depuis un PC, sans toucher au Chromebook — à la moitié des
questions matérielles (GIC, mmc, usb, wifi, panneau). C'est le maximum d'utilité immédiate
que ce dépôt peut offrir.
