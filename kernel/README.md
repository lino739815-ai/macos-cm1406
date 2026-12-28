# kernel/ — recherche sur le noyau

**Statut : `RESEARCH`.** Aucun code exécutable ici, volontairement.

Ce dossier ne contient **aucun** kernelcache Apple, aucun binaire, aucune clé. Il contient
des notes d'ingénierie sur ce qu'il faudrait faire au noyau, et ce que Pectin fait déjà.

## Pourquoi pas de code ?

Écrire des patchs XNU pour MT8189 avant d'avoir mesuré `CurrentEL`, le GIC et le DMA
reviendrait à écrire du code non testable. Le projet s'interdit de produire du code qui ne
peut pas être vérifié (`AGENTS.md` §2).

## Contenu

| Fichier | Sujet |
|---|---|
| `research/notes-xnu-gicv3.md` | ce que XNU attend d'un contrôleur d'interruptions, et le chemin GIC-400 → GICv3 |

## Rappel des contraintes XNU ARM64

* pages de **16 Kio** (`ARM_PGSHIFT 14` dans l'arbre open source) ;
* contrat d'entrée type iBoot (`boot_args` versionnés) ;
* DT au format Apple ;
* AMFI actif ⇒ aucun kext externe (les pilotes sont **injectés** dans le kernelcache) ;
* jeu d'instructions Apple (FlagM, FCMA/FHM, LSE2, PAC) partiellement absent d'un
  ARMv8.2 ⇒ émulation ou patch.

Détail et sources : `docs/FEASIBILITY.md` §3 et `docs/PROJECT_COMPARISON.md`.
