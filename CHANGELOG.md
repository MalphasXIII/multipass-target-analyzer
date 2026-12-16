# Journal des versions

## 2.2.0 — refonte graphique « Midnight Gold »
- Jetons de design uniques (`tokens.py`) : thèmes sombre et clair « Porcelain », mode système, trois densités (compact, standard, confort), grille de 4 pt, rayons, échelle typographique ; contrastes AA vérifiés par test.
- Barre latérale de navigation avec icônes vectorielles au trait, rubrique Séances avec recherche et état vide, actions secondaires regroupées dans un menu.
- Boutons à variantes : principal (or), secondaire, tertiaire, destructif, lien ; états survol, appui, focus, désactivé.
- Menus macOS natifs (Fichier, Édition, Présentation, Aide), apparence et densité modifiables, fenêtre À propos, taille et position de fenêtre mémorisées.
- Identité : logo à trois passes décalées, icône d'application (`assets/`), installeur macOS avec icône.
- Rapport : titre « Compte rendu de séance » dans la langue de l'interface ; palette papier alignée sur les jetons.
- Non fait : animations de transition, VoiceOver, SF Symbols (remplacés par des icônes propres), prise en charge de la réduction des animations.

## 2.1.0 — balistique, fiche de séance, événements
- Mesures : R95, CEP50 (= R50), σ radial, score potentiel si centré ; corrections de tourelle en mm, MIL, MOA et clics (valeur du clic réglable), avec sens (gauche/droite, haut/bas).
- Fiche de séance : arme, optique, zérotage, munition, lot, vitesse initiale, coefficient balistique (G1/G7), vent, température, luminosité, ressenti, champs personnalisés ; compteur de coups par arme et repère d'évolution du R50.
- Événements (F04, F05, F09) : regroupement de séances, historique filtrable, notes, export groupé en ZIP (PDF + photos annotées, F08).
- Photos : annotées avec bandeau de métadonnées (F01, F02), modèles d'étiquette personnalisables (F07), recadrage non destructif (F03).
- Bibliothèque de documents de référence (F10), comparaison côte à côte de deux cartons (F11), contenu du rapport configurable bloc par bloc (F12).
- Base : schéma 5 (migration automatique avec copie préalable). Tests : `test_interface.py`.
- Non couvert : cibles hors carton 140 mm (FFTir, IPSC…), temps de tir par coup, modèle de chute balistique (le coefficient est enregistré et rapporté, pas calculé).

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
