# DUAL_BOOT — priorité de boot et sort de ChromeOS sur CM1406

> Réponse courte : sur un Chromebook, il n'y a **pas** de menu de boot ni
> de réglage « priorité macOS » comme sur un PC UEFI. Le « dual-boot » se
> fait au clavier, à chaque démarrage. Et **ChromeOS n'est jamais supprimé
> automatiquement** : les trois raisons sont écrites ci-dessous, elles sont
> vérifiables dans le code.

## 1. Comment le CM1406 choisit son système [DÉMONTRÉ — modèle depthcharge/vboot]

Le firmware (coreboot + TF-A BL31 + depthcharge) ne connaît pas d'UEFI et
pas de liste de priorité persistante. En mode développeur, trois touches
court-circuitent le boot — c'est **le seul** mécanisme de choix :

| Touche | Ce qui démarre | Notre usage |
|---|---|---|
| **Ctrl+U** | Système sur **clé USB** (slot KERN-A de la clé) | La sonde stage0, puis un jour le bundle XNU |
| **Ctrl+D** | Système sur le **disque interne** | ChromeOS, intact |
| **Ctrl+R** | Mode recovery | Restauration ChromeOS usine |

Deux flags `crossystem` conditionnent Ctrl+U :

```sh
sudo crossystem dev_boot_usb=1 dev_boot_signed_only=0
# dev_boot_usb=1        : autorise le boot USB
# dev_boot_signed_only=0: autorise un payload non signé (notre FIT sonde,
#                         puis le bundle XNU patché — jamais signés Apple)
```

Conséquence : « mettre la priorité sur macOS » n'a pas d'équivalent
automatique. Le geste permanent le plus proche est : clé branchée +
Ctrl+U à chaque allumage. Si un jour le payload vivait sur le disque
interne (slot KERN-A interne), depthcharge le démarrerait alors par
défaut comme ChromeOS aujourd'hui — ce jour n'est pas arrivé (voir §2).

## 2. Pourquoi ChromeOS n'est pas supprimé après le boot macOS

Trois blocages indépendants, chacun suffisant :

1. **Aucun boot macOS n'est encore démontré sur matériel.** Supprimer le
   seul système qui démarre avant d'avoir un journal UART + un boot
   observé, c'est risquer une machine sans aucun OS. Règle du dépôt
   (`AGENTS.md`) : `WORKING` exige une preuve reproductible.
2. **Le pilote eMMC interne est en lecture seule.** `macos/cm1406/soc/
   cm1406_emmc.cc` publie un service mais sa lecture (`readBlocks`)
   retourne `false` : il n'existe aujourd'hui **aucun chemin d'écriture
   propre** vers le disque interne (et c'est volontaire tant que le
   bring-up n'a pas de journal).
3. **Règle USB-only du projet.** Aucune écriture sur eMMC interne ni sur
   la SPI NOR du BIOS n'est autorisée par les scripts du dépôt
   (`scripts/verify_repo.sh` bloque les motifs destructifs ; le stage2
   refuse explicitement les cibles internes).

### Ce qui débloquerait la suppression — la procédure future, pas un script

Dans l'ordre, sans sauter d'étape :

1. Journal stage0 UART propre sur le CM1406 réel (sonde USB, ChromeOS
   intact) — [`BOOT_PROCESS.md`](BOOT_PROCESS.md).
2. Boot XNU observé depuis la **clé USB** (Ctrl+U), pilote eMMC en
   écriture testé, matrice `hardware/compatibility.json` mise à jour
   avec la référence du journal.
3. **Sauvegarde vérifiable** : image du disque interne récupérable +
   restauration (recovery) testée ou documentée.
4. Seulement alors : un chantier « payload interne » dédié, avec
   confirmations explicites à chaque écriture (jamais déclenché par
   `install.sh`, qui reste hôte + USB).

Tant que 1–3 ne sont pas remplis, tout script qui « efface ChromeOS »
serait soit mensonger (il ne peut pas écrire), soit dangereux (il
écrirait sans preuve de retour arrière). Il n'y en a donc pas dans ce
dépôt.

## 3. Restauration (retour à la normale)

```sh
sudo crossystem dev_boot_usb=0 dev_boot_signed_only=1
```

Le disque interne n'a jamais été touché par la phase USB : Ctrl+D
redémarre ChromeOS tel quel.
