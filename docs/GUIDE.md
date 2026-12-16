# Guide complet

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

## Langue

Menu « Langue » en haut à gauche : français, anglais, hindi. Au premier lancement, la langue du système
(anglais si elle n'est pas prise en charge). Le choix est mémorisé. Les textes sont dans `multipass/i18n.py` ;
les en-têtes de l'export CSV ne sont pas traduits.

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

### Voir l'image

Ces réglages ne changent que l'affichage, jamais la photo enregistrée ni la détection.

| Réglage | Comment |
|---|---|
| Zoom | boutons `Zoom −` / `Zoom +` / `Ajuster` (touches `-`, `+`, `0`), molette ou pincement |
| Se déplacer | glisser le fond de l'image (ou bouton du milieu) |
| Rendu | Couleurs, Gris, Négatif, Fausses couleurs |
| Niveaux auto | étire l'histogramme : noir à 0, blanc à 255 |
| Histogramme | glisser les curseurs noir, neutre et blanc |

### Doublons

Chaque carton est comparé aux autres (pris à moins de 7 jours d'écart) : impacts superposés à moins de
1,8 mm, avec le score et l'écart de temps en appui. Un doublon est signalé dans la liste, dans le
compte rendu et à l'import ; rien n'est supprimé. Supprimer le carton en trop, ou cliquer sur
« Ce sont deux cartons différents ».

### Archivage à la validation

« Valider ce carton » réduit les deux images stockées (photo à 900 px, carton redressé à 720 px, JPEG),
soit environ 100 Ko par carton. C'est irréversible dans la base : garder les originaux ailleurs si besoin.
Une nouvelle détection sur un carton archivé est moins fiable.

### Séances

Les photos d'une même journée forment une séance. « Scinder au carton choisi » envoie ce carton et les
suivants dans une nouvelle séance ; « Fusionner avec la précédente » fait l'inverse. À l'import, une photo
rejoint la séance du jour la plus proche en heure. Dans « Impacts cumulés », cocher les séances à réunir.

## Compte rendu

Rapport A4 paginé (en-tête, pied de page « Page n / N », marges de 15 mm), en quatre parties :
**01 Synthèse** (lisible seule), **02 Analyse statistique** (données, observations en trois catégories : mesurée,
limite méthodologique, utilisateur), **03 Détail des cartons** (identifiant stable `C<n>`, statut, photo annotée,
rose de dérive, cercle/ellipse, une ligne par plomb avec direction, distance et confiance ; les cartons exclus sont
listés avec leur motif), **04 Journal de session** (métadonnées, complétude, qualité de reconnaissance, contrôles de
cohérence, anomalies, historique mensuel, versions du rapport, notes) et une annexe méthodologique.
Le **cercle indicatif** (≈ 2σ/√n, pointillé doré) entoure le point moyen. C'est une approximation sans test statistique
formel (tirs indépendants, dispersion proche d'une loi normale) : une dérive dans le cercle ne se distingue pas du bruit,
une dérive hors du cercle est un signal à confirmer, pas une preuve.
**Confiance algorithmique et validation humaine sont deux informations distinctes** : un impact déplacé ou ajouté à la main
est marqué « Corrigé » ou « Manuel » (compté à 100 % de validation), n'entre pas dans la confiance moyenne du moteur, et la confiance
d'origine du moteur est conservée. L'inventaire affiche relevés / attendus et l'écart (« à réconcilier » s'il n'est pas nul),
jamais un taux supérieur à 100 %. Chaque modification manuelle est inscrite au **journal des modifications**
(date, carton, nature, valeur originale et modifiée, version du moteur). Les cartons non validés sont « À vérifier ».
Deux formats : **Complet** (4 parties, journal, calendrier d'activité) et **Synthétique** (1 à 2 pages : synthèse, résultats,
statut des données, notes) ; l'annexe méthodologique est facultative.
Le thème Impression (fond blanc) ou Écran se choisit sous la liste des cartons ; le PDF est toujours en impression.
Chaque export PDF enregistre une version du rapport dans la base ; « Exporter tout en JSON… » sort toutes les séances.
Le rapport ne donne aucun conseil de réglage ni cause : il décrit des mesures. « Groupement et dérive » cumule les cartons cochés
dans la liste à gauche ; le PDF suit cette sélection. Le groupement donne le plus petit **cercle** contenant
tous les plombs (Ø et surface) et la plus petite **ellipse** (D1, D2, angle du grand axe depuis l'horizontale,
surface). Dimensions bord des plombs compris ; surfaces en mm².

## Détection multipasse

Quatre analyses indépendantes proposent des centres d'impact sur la photo redressée :

| Passe | Ce qu'elle cherche |
|---|---|
| fond | écart à la médiane des pixels situés à la même distance du centre |
| modèle | différence avec un carton vierge de référence (`multipass/reference.png`) |
| matière | teintes qui ne sont ni du papier ni de l'encre (trous gris, noirs profonds) |
| contour | arcs de cercle au diamètre du plomb, absents de l'impression |

Les propositions proches sont regroupées. Un modèle logistique (`multipass/modele.json`) note chaque
groupe à partir de l'accord entre passes, de la forme et du bord du trou : c'est la **confiance**.
Le centre retenu est la moyenne des positions des passes, pondérée par leur réponse.

- confiance ≥ 50 % : impact retenu ;
- 12 à 50 % : retenu seulement pour compléter le nombre de « Plombs tirés », affiché en orange ;
- sous 12 % : écarté. Mieux vaut un impact manquant qu'un impact inventé.

Mesure sur neuf cartons réels (87 impacts repérés à l'œil, chaque carton noté par un modèle entraîné
sur les huit autres) : **82 trouvés, 5 oubliés, 3 inventés**, erreur de position médiane 0,3 mm.
Confiance ≥ 80 % : 71 détections justes sur 72. L'ancienne détection à une passe : 72 / 15 / 11.
Ces chiffres sont un peu optimistes : les réglages et le carton de référence viennent des mêmes
photos, d'un seul modèle de carton. Sur d'autres cartons ou un autre éclairage, attendre moins bien.

## Calibrage

1. Le visuel noir (ellipse) donne une première position et l'échelle apparente.
2. Une homographie corrige la perspective ; les chiffres imprimés fixent la rotation.
3. Les lignes des anneaux sont relevées tous les 2°, avec une position sous-pixel par
   **interpolation quadratique** (sommet de la parabole).
4. Un **polynôme de degré 2** en x et y, pour chaque axe, est ajusté par moindres carrés robustes :
   `d(x,y) = a0 + a1·x + a2·y + a3·x² + a4·x·y + a5·y²`. Il corrige le résidu d'angle et la courbure du carton.
5. Le **centre** de la cible est l'image de (0,0) par cette transformation.

Si une ombre ou un reflet trompe le visuel noir, les lignes des anneaux prennent le relais. Un calibrage
à plus de 0,5 mm d'erreur est **refusé** plutôt que noté. Le recalage tient sous une ombre portée, mais
la détection des impacts, elle, s'y trompe : photographier en lumière uniforme, sans ombre ni reflet.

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
progression ; cartons d'essai ; compte rendu PDF ; export CSV et JSON ; sauvegarde.
Comparaison avec les logiciels de stand : [FONCTIONNALITES.md](../FONCTIONNALITES.md).

## Données

`~/Documents/MultipassTargetAnalyzer/` : base SQLite et photos. Rien ne sort de la machine.

## Limites

- Le détecteur est entraîné sur un carton de 140 mm et des plombs de 4,5 mm.
- La détection se trompe encore sur les trous fusionnés, les déchirures et certains trous sombres sur le noir.
  La validation à l'œil reste nécessaire.
- L'ordre des tirs n'est pas déductible d'une photo finale.

## Développement

```bash
pip install -r requirements.txt
python tests/test_bout_en_bout.py
```

Le test fabrique un carton synthétique vu de travers. Le workflow `.github/workflows/macos.yml`
l'exécute sur macOS à chaque push.


## Réglages, sauvegardes et corbeille

L'onglet **Réglages** regroupe : la conservation des photos d'origine à la validation, la sauvegarde (ZIP avec empreintes), sa vérification, la restauration dans un dossier vide, le diagnostic (intégrité de la base, fichiers manquants ou orphelins), le vidage de la corbeille et les exports. Supprimer un carton ou une séance déplace ses photos dans `corbeille/` ; rien n'est détruit avant « Vider la corbeille ». Au lancement d'une version plus récente, la base est migrée après une copie `multipass.db.avant-vN`. La liste des séances se filtre par date, lieu, titre ou notes.

## Fiche de séance, événements, photos annotées

- **Fiche de séance…** (onglet Compte rendu) : matériel, munition, vitesse, coefficient, conditions, ressenti, champs personnalisés. Une donnée non saisie apparaît « n.d. » dans le rapport, jamais comme un zéro.
- **Réglage et balistique** : la correction ramène le point moyen sur le point visé (distance de la séance, 1 mm à 1 m = 1 MIL). Le clic se règle dans la fiche. Pas de modèle de chute : le coefficient balistique est consigné, pas calculé.
- **Contenu du rapport…** : active ou non chaque bloc (matériel, balistique, mesures, observations, détail des cartons, qualité, contrôles, journal, historique, notes).
- **Événements** : regroupe des séances (match, entraînement), filtre par texte, dates ou arme, notes, export ZIP (PDF de chaque séance + photos annotées).
- **Recadrer** (onglet Cartons) : non destructif, les images ne changent pas ; **Exporter la photo annotée** applique le modèle d'étiquette choisi dans Réglages.
- **Comparer** : deux cartons côte à côte avec leurs mesures et l'écart.
