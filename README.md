<div align="center">

# 🎯 MULTIPASS TARGET ANALYZER

### Tu tires. Tu photographies. Il compte.

Une photo de ton carton devient un score, une dérive, un groupement et une courbe de progression.<br>
Sur Mac, en local, sans matériel de cible électronique.

Interface en **français**, **English** et **हिन्दी**

**[Installer](#installer-en-3-commandes)** · **[Guide complet](docs/GUIDE.md)** · **[Fonctions comparées](FONCTIONNALITES.md)**

<img src="docs/banniere.jpg" alt="À gauche la photo du carton, à droite le carton redressé avec les impacts repérés et numérotés" width="100%">

</div>

## Ce que ça donne en vrai

Cinq séances réelles au Crosman 1377 à 7 m, 225 plombs. Toutes les images de cette page en viennent.

| | 06/12 | 09/12 |
|---|:---:|:---:|
| Moyenne par plomb (carton) | 5,4 | **8,3** |
| Dérive du point moyen | 35,3 mm | **2,8 mm** |

Ce sont la pire et la meilleure séance, à trois jours d'écart. La courbe complète, rechutes comprises, est [plus bas](#tu-progresses-ou-tu-te-racontes-des-histoires-).

## Chaque impact, noté

Le carton est redressé, les trous repérés, chacun avec sa valeur carton, son équivalent ISSF et un
**indice de confiance**. Un point mal placé ? Tu le glisses à la souris.

<img src="docs/carton.jpg" alt="Onglet Cartons : carton redressé, dix impacts numérotés, scores et confiance" width="100%">

## Le compte rendu façon stand de tir

Rapport A4 sobre, en quatre parties (synthèse lisible seule, analyse statistique, détail des cartons, journal de session) plus une annexe méthodologique. Cercle indicatif ≈ 2σ/√n, confiance algorithmique séparée de la validation humaine, inventaire à réconcilier, qualité d'image, journal des modifications, calendrier d'activité, versions du rapport. Format complet ou synthétique, export PDF vectoriel, thème impression ou écran.

<img src="docs/compte-rendu.jpg" alt="Compte rendu de séance : synthèse et détail des cartons" width="100%">

## Où partent tes plombs

Cumule les séances de ton choix. La croix rouge est ton point moyen : c'est ta correction à faire.

<img src="docs/cumul.jpg" alt="225 impacts cumulés sur la cible, avec point moyen et cercle R50" width="100%">

Une carte de chaleur est aussi disponible.

## Tu progresses, ou tu te racontes des histoires ?

<img src="docs/progression.jpg" alt="Courbes de moyenne, dérive et groupement séance après séance" width="100%">

## Pour les trous douteux

Fausses couleurs, niveaux automatiques, histogramme, zoom.

<img src="docs/fausses-couleurs.jpg" alt="Carton en fausses couleurs, zoomé sur les impacts" width="100%">

## Et aussi

- 🌍 **Trois langues** : français, English, हिन्दी, compte rendu PDF compris
- 📸 **Détection en quatre passes** croisées, pas un simple seuil de gris
- 📐 **Correction de l'angle de prise de vue** : pas besoin de photographier bien en face
- 👯 **Détection des doublons** : deux photos du même carton ne comptent pas double
- 🗂️ **Séances automatiques** d'après l'heure des photos, à scinder ou fusionner
- 🗜️ **Archivage léger** : environ 100 Ko par carton validé (ou conserve l'original, au choix)
- 🛟 **Données protégées** : corbeille, sauvegarde vérifiée par empreintes, restauration contrôlée, migrations avec copie préalable, diagnostic
- 🔒 **Rien ne sort de ta machine** : ni compte, ni cloud
- 🎨 **Interface soignée** : thèmes sombre, clair et système, trois densités, barre latérale, menus macOS ([design](docs/DESIGN.md))
- 🎯 **Balistique** : R50/CEP50, R95, σ radial, score si centré, corrections de tourelle (mm, MIL, MOA, clics)
- 📓 **Fiche de séance** (arme, optique, munition, météo, ressenti, champs perso), **événements** regroupant des séances, photos annotées, comparaison côte à côte, contenu du rapport configurable
- 📤 Export CSV et JSON ([formats](docs/FORMATS.md))

## Installer en 3 commandes

Il faut un Mac et Python 3.9 ou plus récent.

```bash
git clone https://github.com/MalphasXIII/multipass-target-analyzer.git
cd multipass-target-analyzer
bash lancer.command
```

Pour avoir l'application dans `~/Applications` : `bash installer_app.command`.
Sans git : « Code > Download ZIP », décompresser, puis `bash lancer.command`.

Ensuite : envoie les photos **originales** sur le Mac (AirDrop), « Importer des photos », vérifie, valide.

Tests : `python tests/test_i18n.py`, `python tests/test_donnees.py`, `python tests/test_bout_en_bout.py`, `python tests/test_interface.py`.
Journal des versions : [CHANGELOG](CHANGELOG.md) · [dépendances](docs/DEPENDANCES.md) · [distribution](docs/DISTRIBUTION.md).

## Avant de te lancer

- Conçu pour les **cartons 140 mm du modèle ci-dessus** et des plombs de 4,5 mm. Un autre carton demande
  une adaptation du code.
- Photographie en **lumière uniforme**. Sous une ombre ou un reflet, la détection se trompe.
- Elle n'est pas infaillible : sur neuf cartons réels, 82 impacts trouvés sur 87, 3 inventés
  ([détail de la mesure](docs/GUIDE.md#détection-multipasse)). **Vérifie chaque carton.**
- L'équivalent ISSF est un repère pour te comparer à toi-même, pas un score homologué.
