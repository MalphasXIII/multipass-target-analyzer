# Formats et stockage

Dossier des données : `~/Documents/MultipassTargetAnalyzer` (ou la variable `MULTIPASS_HOME`).

| Élément | Contenu |
|---|---|
| `multipass.db` | Base SQLite : `session` (fiche : optique, zérotage, munition, lot, vitesse, bc, bc_modele, vent, temperature, lumiere, ressenti, clic, clic_unite, evenement_id), `carton` (recadrage en fractions), `impact`, `journal`, `rapport`, `distinct_pair`, `evenement`, `champ` / `champ_valeur` (champs personnalisés), `reference`. Version de schéma dans `PRAGMA user_version` (actuellement 5). |
| `images/` | Photo importée et carton redressé de chaque carton. |
| `originaux/` | Photos d'origine conservées à la validation (si le réglage est actif). |
| `references/` | Documents de référence ajoutés par l'utilisateur. |
| `corbeille/` | Éléments supprimés (`meta.json` + fichiers), récupérables à la main jusqu'au vidage. |
| `reglages.json` | Langue, thème, côté du carton, conservation des originaux. |
| `multipass.db.avant-vN` | Copie de la base avant migration depuis la version N. |

## Impacts
`x`, `y` en unités du carton redressé (mm réels = valeur × côté / taille de travail) ; `confiance` = indice affiché (1,0 pour un impact saisi à la main), `conf_algo` = confiance du moteur conservée, `manuel` = 1 si saisi ou déplacé par l'utilisateur. Une valeur absente (NULL) n'est pas un zéro.

## Exports
- CSV (`;`, UTF-8 avec BOM) : séance, carton, prise, essai, x_mm, y_mm, points, décimal, ISSF, confiance, manuel.
- JSON : séances, statistiques, cartons, impacts (origine, confiance algorithmique), journal, versions de rapport.

## Sauvegarde
ZIP contenant `multipass.db` (instantané cohérent), les images, `reglages.json` et `manifest.json` (nom, taille, SHA-256 de chaque fichier, version du logiciel, schéma). La corbeille n'y figure pas. Restauration : Réglages → Restaurer, toujours dans un dossier vide ; l'archive est vérifiée avant et la base restaurée contrôlée après. Pour l'utiliser : `MULTIPASS_HOME=/chemin/restauré`.
