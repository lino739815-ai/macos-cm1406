# Contribuer

1. Lire `AGENTS.md`, `docs/HARDWARE.md` et `docs/FEASIBILITY.md`.
2. Vérifier le statut du composant dans `hardware/compatibility.json` ;
   toute affirmation nouvelle cite sa source DTS amont (fichier:ligne quand
   c'est un registre) ou un journal reproductible.
3. Écrire le test d'abord (`tests/`), puis le code ; `scripts/check.sh`
   doit passer avant proposition.
4. Pas de code GPL copié (le dépôt est MIT) : citer les fichiers amont.
5. Pas de binaire Apple ni de firmware non redistribuable dans Git.
6. Un composant ne passe `WORKING` qu'avec commande + journal + date + matériel.
