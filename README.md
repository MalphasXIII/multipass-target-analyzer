# MULTIPASS TARGET ANALYZER

Analyse de cartons de tir 10 m à partir de photos, sur Mac : détection des impacts, calibrage,
notation carton et équivalent ISSF, statistiques, historique des séances.

## Installation (Mac)

Prérequis : Python 3.9 ou plus récent.

```bash
git clone https://github.com/MalphasXIII/multipass-target-analyzer.git
cd multipass-target-analyzer
bash lancer.command          # installe puis lance
bash installer_app.command   # facultatif : crée l'application dans ~/Applications
```

Sans git : « Code > Download ZIP » sur GitHub, décompresser, puis `bash lancer.command`.

## Utilisation

1. Envoyer les photos **originales** au Mac (AirDrop) : elles contiennent l'heure de prise de vue.
2. Saisir le **côté du carton** en mm (140 par défaut), puis « Importer des photos ». Une séance par jour.
3. Vérifier chaque carton et le valider.

### Corriger les impacts

| Action | Comment |
|---|---|
| Déplacer | mode `D`, glisser ; flèches = 0,1 mm, Maj + flèches = 1 mm |
| Ajouter | mode `A`, cliquer (y compris sur un impact existant : trous fusionnés) |
| Retirer | mode `R` et clic, ou clic droit, ou `Suppr` sur l'impact sélectionné |
| Annuler | `⌘Z` |

« Contrôler le calibrage » superpose les anneaux théoriques et le centre à la photo redressée.

## Calibrage

1. Le visuel noir (ellipse) donne une première position et l'échelle apparente.
2. Une homographie corrige la perspective.
3. Les lignes des anneaux sont relevées tous les 2°, avec une position sous-pixel par
   **interpolation quadratique** (sommet de la parabole).
4. Un **polynôme de degré 2** en x et y, pour chaque axe, est ajusté par moindres carrés robustes :
   `d(x,y) = a0 + a1·x + a2·y + a3·x² + a4·x·y + a5·y²`. Il corrige le résidu d'angle et la courbure du carton.
5. Le **centre** de la cible est l'image de (0,0) par cette transformation.

Toutes les dimensions sont proportionnelles au côté saisi. Modèle de carton pris en charge :
cercle 1 = 0,940 × côté, visuel noir (zones 7 à 10) = 0,386 × côté. Pour 140 mm : 132 mm et 54 mm.
À vérifier à la règle ; un autre modèle de carton demande d'adapter `RATIOS` dans `multipass/vision.py`.

## Notation

- Le plomb (4,5 mm par défaut) qui touche la ligne compte la zone supérieure. Décimales au dixième.
- Équivalent ISSF : mêmes impacts en mm, rapportés à 10 m, sur la cible pistolet 10 m
  (10 = 11,5 mm, mouche = 5 mm, écart entre zones = 8 mm au rayon). Ce n'est pas un score homologué.

## Fonctions

Séries, total, décimal, moyenne, 10 et mouches ; point moyen, dérive et test de significativité,
rayon moyen, R50, écart extrême, écarts-types ; score recentré ; impacts isolés ; carte de chaleur ;
progression ; cartons d'essai ; compte rendu PDF ; export CSV ; sauvegarde.
Comparaison avec les logiciels de stand : [FONCTIONNALITES.md](FONCTIONNALITES.md).

## Données

`~/Documents/MultipassTargetAnalyzer/` : base SQLite et photos. Rien ne sort de la machine.

## Limites

- La détection se trompe sur les trous fusionnés, les déchirures et certains trous sombres sur le noir.
  La validation à l'œil reste nécessaire.
- L'ordre des tirs n'est pas déductible d'une photo finale.

## Développement

```bash
pip install -r requirements.txt
python tests/test_bout_en_bout.py
```

Le test fabrique un carton synthétique vu de travers. Le workflow `.github/workflows/macos.yml`
l'exécute sur macOS à chaque push.
