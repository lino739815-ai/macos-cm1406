# graphics/research — ce qui mériterait (peut-être) un jour un effort

**Statut : `RESEARCH`.** Aucune tâche planifiée, aucune échéance.

## La seule question qui vaut la peine d'être posée

> Sur macOS ARM64, WindowServer accepte-t-il de fonctionner **sans device Metal** ?

* Sur x86, Anathema obtient un bureau sans accélération — mais c'est une pile différente.
* Sur ARM64, Pectin publie un device Metal et décrit un compositeur qui passe par lui.
* Aucun document public ne tranche la question.

C'est le **verrou V4** de `docs/FEASIBILITY.md`. Il ne coûte rien à documenter et
beaucoup à supposer.

## Si V4 était favorable (hypothèse, pas plan)

| Étape | Contenu | Dépendance |
|---|---|---|
| 1 | pilote display minimal : un mode, double buffer, curseur logiciel | pilote eDP |
| 2 | composition logicielle (CPU) du contenu de fenêtres | comportement de WindowServer |
| 3 | accélération 2D (blits/remplissages) | pilote GPU 2D inexistant |
| 4 | 3D / Metal | compilateur AIR→ISA Mali, pilote Metal |

Les étapes 3 et 4 n'ont **aucune** base existante pour Mali. Aucun travail n'est engagé.

## Ce qu'on ne fera pas ici

* réutiliser `graphics/*` de Pectin (V3D) ;
* considérer un pilote DRM Linux (Panfrost) comme une base de pilote macOS ;
* annoncer une « accélération graphique » dans la feuille de route.
