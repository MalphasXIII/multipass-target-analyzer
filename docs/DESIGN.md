# Design — Midnight Gold

Source unique : `multipass/tokens.py` (couleurs, espacements, rayons, densités, échelle typographique). `theme.py` en tire la feuille de style de l'interface, `pages.py` la palette du rapport.

- **Surfaces** : fond `bg`, navigation `side`, panneaux `surface`, menus `surface2` ; sélection et survol teintés ; bordures d'un pixel, ombres réservées aux éléments flottants.
- **Or** (`accent`) : une action principale par écran, l'élément actif de la navigation, le focus ; jamais en décor.
- **Couleurs fonctionnelles** : ok, info, avertissement, erreur ; toujours accompagnées d'un texte ou d'une icône.
- **Boutons** : propriété `variant` = `primary`, `tertiary`, `destructive`, `link` ; sans propriété = secondaire.
- **Typographie** : polices système (SF Pro sur Mac), Inter à défaut, Noto Sans Devanagari pour le hindi ; chiffres tabulaires quand Qt le permet.
- **Densités** : compact 13/28/30, standard 14/34/36, confort 16/40/44 (texte, bouton, ligne).
- **Accessibilité** : `tests/test_design.py` impose 4,5:1 pour tous les textes sur toutes les surfaces, dans les deux thèmes, et pour le texte du bouton principal.
- **Icônes** : `icons.py`, trait de 1,75 sur grille de 24, couleur héritée du composant.
