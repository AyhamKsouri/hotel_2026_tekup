# ml/ : prévision d'occupation

Étude d'apprentissage automatique du projet : prévoir le taux d'occupation des 60 prochaines nuits à partir des
réservations déjà enregistrées. Le modèle retenu (XGBoost) est utilisé par l'application
(`gestion_hotel/forecast.py`). On le voit sur la fiche de chaque hôtel, sur le tableau de bord du propriétaire et dans
les pages **Analyse IA** (`gestion_ia/`) :
- conseils de prix, effectif de ménage, avis sur les congés et arrivées à risque ;
- matching des candidats avec les offres d'emploi ;
- contrôles des hôtels à vérifier.

- **Journal complet** (données, nettoyage, comparaison des modèles, choix, limites) : [NOTES.md](NOTES.md)
- Données : *Hotel booking demand* (Antonio, de Almeida & Nunes, 2019), CC BY 4.0, non versionnées :
  `python ml/download_data.py`
- Résultats chiffrés : `reports/*.csv`, `reports/*.json` ; figures : `reports/figures/`
- Modèle livré : `models/occupancy_pickup.joblib` (0,5 Mo) et `models/occupancy_pickup.json`

| Fichier | Rôle |
|---------|------|
| `common.py` | chargement, nettoyage, variables de calendrier, style des figures |
| `01_explore.py` | profil du jeu de données |
| `02_occupancy.py` | des réservations aux nuits ; réservations déjà enregistrées à 7/14/30/60 jours |
| `03_forecast.py` | comparaison : an dernier, pick-up classique, Prophet, Random Forest, XGBoost |
| `04_cancellation.py` | étude des annulations (non livrée, voir NOTES.md étape 6) |
| `05_app_model.py` | entraînement et enregistrement du modèle de l'application |

Installation : `pip install -r requirements-ml.txt`. Sans ces bibliothèques, l'application fonctionne et
masque simplement la prévision.
