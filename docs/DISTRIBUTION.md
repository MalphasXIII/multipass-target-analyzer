# Distribution

- **Aujourd'hui** : `installer_app.command` crée une application qui dépend du dossier source et d'un environnement Python local.
- **Application autonome** : pousser une étiquette `vX.Y.Z` déclenche `.github/workflows/release.yml` (PyInstaller sur macOS) ; l'archive et `SHA256SUMS.txt` sont attachés à la publication. Ce workflow n'a pas encore été exécuté.
- **Signature et notarisation** : nécessitent un compte Apple Developer (certificat « Developer ID », `codesign`, `notarytool`). Sans elles, macOS demande une validation manuelle au premier lancement (clic droit → Ouvrir).
- **Mise à jour** : remplacer l'application ; les données restent dans `~/Documents/MultipassTargetAnalyzer`, migrées automatiquement avec copie préalable (`multipass.db.avant-vN`) — le retour arrière consiste à remettre l'ancienne version et cette copie.
- **Signaler un bug** : ouvrir un ticket GitHub avec la version (Réglages), les étapes, et le résultat du diagnostic ; ne pas joindre de photos personnelles sans le vouloir.
