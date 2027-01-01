# macos/metal — pourquoi il n'y a (volontairement) presque rien ici

Le projet de référence `macos_n1x` contient `NVMetal.bundle` : un compilateur
AIR→SASS complet et un pilote Metal natif pour le GPU NVIDIA Blackwell du N1X,
rendus possibles par les pilotes ouverts MIT de NVIDIA
(`open-gpu-kernel-modules`) et une ISA documentée.

Sur le CM1406, la situation est l'inverse :

| | N1X (référence) | CM1406 |
|---|---|---|
| GPU | NVIDIA GB20B | ARM Mali-G57 (Valhall JM) |
| Pilote ouvert du constructeur | oui (MIT) | **non** |
| ISA documentée | oui (par les headers RM) | **non** (reverse Panfrost/Panthor, Linux) |
| Backend Metal existant | écrit dans le projet | **aucun, nulle part** |

`CM1406MetalPlugin` retourne donc `nil` de façon déterministe et journalise
`BLOCKED`. Écrire ici un « faux » device Metal qui prétendrait fonctionner
serait exactement le type de résultat inventé que `AGENTS.md` interdit.

Le chemin graphique visé à la place : `macos/graphics/CM1406Framebuffer`
(framebuffer linéaire eDP, sans accélération). Si un jour un backend
AIR→Valhall existe (projet amont type PanVK-Metal), ce dossier l'accueillera ;
en attendant, statut `BLOCKED` (`hardware/compatibility.json` → `gpu`).
