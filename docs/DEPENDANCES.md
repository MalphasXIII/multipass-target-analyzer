# Dépendances

| Paquet | Rôle | Plage |
|---|---|---|
| PySide6 | interface, rapport PDF | >=6.6,<7 |
| opencv-python-headless | détection et redressement | >=4.8,<5 |
| numpy | calcul | >=1.24,<3 |
| Pillow | lecture des photos | >=10,<13 |
| pillow-heif | photos HEIC | >=0.13,<2 |

Outils de développement : `requirements-dev.txt` (PyInstaller, pip-audit). La CI lance `pip-audit` à chaque poussée (informatif). Les licences de ces paquets sont celles de leurs auteurs (LGPL pour PySide6/Qt, Apache-2.0 pour OpenCV, HPND pour Pillow, BSD pour numpy) : à vérifier avant toute redistribution.
