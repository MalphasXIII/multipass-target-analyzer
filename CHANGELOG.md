# Journal des versions

## 2.0.0 — intégrité et robustesse des données
- Base : migrations numérotées (`PRAGMA user_version`), copie `multipass.db.avant-vN` avant toute migration, retour à la base d'origine si une migration échoue.
- Sauvegarde : instantané SQLite cohérent, `manifest.json` (tailles, SHA-256, version, schéma), écriture atomique ; vérification et restauration dans un dossier neuf, contrôlée.
- Suppressions : cartons et séances vont dans `corbeille/` (récupérables) ; vidage explicite dans Réglages.
- Réglage « conserver la photo d'origine à la validation » (dossier `originaux/`).
- Diagnostic : contrôle d'intégrité SQLite, fichiers manquants, fichiers orphelins.
- Robustesse : image absente ou illisible n'interrompt plus l'analyse ni le rapport.
- Interface : onglet Réglages, recherche dans les séances, jetons de design partagés entre l'application et le rapport.
- Traductions : un texte non traduit s'affiche en français au lieu de lever une erreur ; test automatique de couverture FR/EN/HI.
- Tests : `test_i18n.py`, `test_donnees.py` en plus du test de bout en bout ; CI exécute les trois et audite les dépendances.
- Dépendances bornées (`requirements.txt`), `requirements-dev.txt`.
- Publication : workflow de construction d'une application macOS autonome (non signée).

## 1.2.0
Rapport A4 refondu, confiance algorithmique séparée de la validation humaine, journal des modifications, calendrier d'activité.
