# graphics/ — recherche graphique

**Statut : `BLOCKED`** (accélération) / `RESEARCH` (affichage simple).

Ce dossier ne contient **aucun** pilote GPU et n'en planifie aucun. Il contient la
documentation de ce qui serait nécessaire, et la raison pour laquelle ce n'est pas
planifiable.

## Résumé en cinq lignes

1. Le compositeur de macOS ARM64 dessine **via Metal** (constat de Pectin).
2. Aucun backend Metal pour GPU Mali n'existe publiquement.
3. L'ISA Mali (Valhall) est connue par reverse engineering (Panfrost/Panthor), pas documentée.
4. Pectin a dû écrire ≈41 000 lignes pour un GPU **documenté** (VideoCore VII).
5. Donc : `BLOCKED`, sans échéance, et **hors périmètre** du projet.

Détail : `docs/GRAPHICS.md`.

## Contenu

| Fichier | Sujet |
|---|---|
| `research/README.md` | ce qu'il faudrait étudier pour lever (ou non) le verrou V4 |
