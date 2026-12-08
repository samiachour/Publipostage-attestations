# Plateforme de publipostage d'attestations

Application Streamlit pour importer des personnes depuis Excel/CSV, gérer des modèles HTML, associer les variables, prévisualiser et générer des PDF.

## Installation

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/init_demo.py
streamlit run app.py
```

Ouvrir `http://localhost:8501`.

Une base vide reste vide ; pour (re)créer explicitement les modèles et les données de démonstration, exécutez `python scripts/init_demo.py`.

## Utilisation

1. Importez un fichier XLSX, XLS ou CSV depuis votre appareil, ou collez un lien Google Drive partagé avec l’option « Toute personne disposant du lien ». La taille maximale est de 20 Mo. Pour un classeur multi-feuilles, nommez chaque feuille selon le modèle auquel ses données correspondent.
2. Dans **Gestion des modèles**, choisissez « Créer un nouveau modèle » ou sélectionnez un modèle enregistré pour modifier son nom et son contenu, puis enregistrez les modifications.
   Vous pouvez aussi saisir un code qualité propre au modèle ; il apparaît verticalement en bas à droite de chaque PDF, y compris l’aperçu et le PDF regroupé.
   L’éditeur visuel permet de modifier le texte et sa mise en forme sans écrire de HTML. Les signatures et cachets ne sont intégrés qu’après confirmation de l’autorisation d’usage.
3. Dans **Gestion des modèles**, choisissez le modèle, puis ouvrez l’onglet **Configuration** pour associer ses variables à des colonnes ou à des valeurs fixes.
   La règle **Masquer le paragraphe si une valeur est manquante** retire le paragraphe complet dès qu’une variable qu’il contient est vide.
4. Vérifiez une personne dans **Prévisualisation**.
5. Sélectionnez les personnes et générez les PDF.
   Chaque attestation reçoit un numéro unique au format `ATT-AAAA-000001`. Un QR code est ajouté si une URL de vérification HTTPS a été renseignée dans **Paramètres**.
6. Re-téléchargez les archives depuis **Historique**.

Les modèles utilisent les variables `{{NOM}}`, `{{PRENOM}}`, `{{CIN}}`, `{{NUM_INSCRIPTION}}`, `{{SPECIALITE}}`, `{{CLASSE}}`, `{{ANNEE_UNIVERSITAIRE}}`, `{{DATE_NAISSANCE}}`, `{{DATE_GENERATION}}`. Toute colonne Excel peut être associée dynamiquement. Lorsqu’un modèle est sélectionné, l’application utilise automatiquement la feuille portant son nom ; la correspondance ignore les espaces de début/fin et la casse.

Dans **Paramètres**, téléversez ou téléchargez le logo global et configurez l’URL publique HTTPS pour les QR codes. La page **Vérifier une attestation** confirme le numéro et le modèle sans révéler de données personnelles. Tant que l’application n’est pas publiée sur une URL HTTPS accessible, laissez cette URL vide : aucun QR de vérification ne sera produit.

## Déploiement Linux

```bash
docker compose up -d --build
```

Application disponible sur `http://localhost:8501`.

## Données personnelles

Les données importées restent dans la session jusqu'au rechargement de l'application. SQLite conserve les modèles, l'historique et les numéros/tokens de vérification, mais aucune donnée personnelle de titulaire dans les enregistrements de vérification. Les PDF générés sont conservés sous `generated/` jusqu'à suppression manuelle. Limitez l'accès réseau avec un reverse proxy HTTPS et activez l'authentification avant tout usage réel.
