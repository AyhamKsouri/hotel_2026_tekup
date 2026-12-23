# Apprentissage automatique : journal de bord

Ce fichier note chaque étape dans l'ordre où elle a été faite : les données, les décisions, les chiffres obtenus.
Tous les chiffres viennent des fichiers de `ml/reports/`, produits par les scripts `01_…` à `05_…`.

---

## Étape 0. Ce que l'on pourrait faire, et ce que l'on fait

Cinq idées pour ce projet, classées après étude :

| # | Idée | Données disponibles | Utilité dans l'application | Verdict |
|---|------|---------------------|----------------------------|---------|
| A | **Prévoir l'occupation des 30 à 60 prochaines nuits** (US26–US28) | Oui : jeu public de 119 390 réservations, puis l'historique de l'hôtel | Planning du ménage et de la réception (RH), achats du chef, prix, ouverture des offres d'emploi saisonnières | **Retenue** |
| B | Prédire les annulations et les absences (no-show) | Oui pour le jeu public, mais notre application n'enregistre pas encore le canal, l'acompte, le segment | Surréservation maîtrisée, relance des clients à risque | Étudiée (étape 6) : pas assez fiable avec nos champs actuels |
| C | Tarification dynamique | Non : il faudrait observer la réaction de la demande aux prix | Revenu | Plus tard, sur la base de A |
| D | Rapprocher candidats et offres d'emploi | Aucune donnée étiquetée (embauches réussies) | Recrutement | Pas encore de l'apprentissage : des règles suffisent |
| E | Analyser les avis clients | L'application n'a pas d'avis | Qualité | Sans objet aujourd'hui |

**Recommandation : A.** C'est la seule idée qui a à la fois de vraies données, une mesure d'erreur simple à
expliquer et un usage direct par trois rôles de l'application (propriétaire, RH, chef). Elle correspond aux
user stories de statistiques et de prévision du cahier des charges.

Bibliothèques choisies : **XGBoost** (gradient boosting), **Random Forest** (scikit-learn) et **Prophet**
(séries temporelles de Meta), comparés à deux méthodes simples qui servent de référence.

---

## Étape 1. Les données (`01_explore.py`)

- **Source** : *Hotel booking demand*, Antonio, de Almeida et Nunes, *Data in Brief* 22 (2019) 41–49,
  doi:10.1016/j.dib.2018.11.126. **Licence CC BY 4.0.** Copie TidyTuesday du 11/02/2020,
  téléchargée par `download_data.py` qui vérifie l'empreinte SHA-256.
- **Contenu** : 119 390 réservations, 32 colonnes, de **deux hôtels réels au Portugal** (un hôtel balnéaire en
  Algarve : 40 060 réservations ; un hôtel de ville à Lisbonne : 79 330 réservations).
- **Période** : arrivées du 01/07/2015 au 31/08/2017.
- **Annulations** : 37,0 % en tout (ville 41,7 %, balnéaire 27,8 %).

Valeurs manquantes et anomalies relevées :

| Colonne | Problème | Nombre |
|---------|----------|--------|
| `children` | vide | 4 |
| `country` | vide | 488 |
| `agent` | vide (réservation directe) | 16 340 |
| `company` | vide (client particulier) | 112 593 |
| adultes + enfants + bébés | égal à 0 | 180 |
| `adr` (prix moyen par nuit) | négatif | 1 |
| `adr` | supérieur à 1 000 € (5 400 €) | 1 |

Deux pièges connus de ce jeu de données, vérifiés ici :

- **Acompte « Non Refund »** : 99,4 % de ces réservations sont annulées, contre 28,4 % sans acompte. C'est
  l'inverse du bon sens. Cela s'explique par la manière dont l'hôtel saisissait ces réservations (groupes,
  surréservation), pas par le comportement des clients.
- **Pays** : 56,6 % d'annulation pour le Portugal contre 23,6 % pour les autres pays. Le pays est souvent
  saisi à l'arrivée : une réservation annulée garde la valeur par défaut, le Portugal.

Ces deux colonnes laissent passer de l'information connue seulement après coup (une « fuite ») : on les écarte
pour prédire les annulations (étape 6).

Figures : `reports/figures/01_bookings_per_month.png` et `01_cancel_by_lead_time.png`. Plus la réservation
est faite tôt, plus elle est annulée : 10 % à moins d'une semaine, 68 % à plus d'un an.

---

## Étape 2. Nettoyage (`common.py`)

| Décision | Raison |
|----------|--------|
| `children` vide → 0 ; `country` vide → `UNK` ; `agent`/`company` vides → 0 | Absence = « aucun », pas une donnée perdue |
| On retire les 180 réservations sans personne et les 2 prix aberrants (182 lignes, 0,15 %) | Réservations impossibles ou fautes de saisie |
| Date d'arrivée = année + mois + jour ; date de réservation = arrivée − `lead_time` | Le jeu ne donne pas la date de réservation directement |
| Date d'annulation = `reservation_status_date` quand la réservation est annulée | Pour savoir ce qui était encore « dans les livres » à une date donnée |
| Repas `Undefined` = `SC` (sans repas) | Indication des auteurs |

---

## Étape 3. De la réservation à la nuit (`02_occupancy.py`)

Une prévision d'occupation se fait **nuit par nuit**, il faut donc changer d'unité :

1. Chaque réservation non annulée est découpée en nuits : 403 624 nuits-chambres en tout.
2. On compte les chambres occupées chaque nuit. On garde du 15/07/2015 au 31/08/2017, soit 779 nuits par hôtel.
   Les deux premières semaines sont écartées, car des séjours y ont commencé avant le début des données.
3. **Capacité** : le jeu ne la donne pas (hôtels anonymes). On l'estime par le 99,5ᵉ centile des chambres
   occupées : **225 chambres** (ville) et **184 chambres** (balnéaire). Occupation moyenne : 76,4 % et 81,9 %.
4. **Réservations déjà enregistrées** : pour chaque nuit et chaque horizon h (7, 14, 30, 60 jours avant), on
   compte les réservations faites avant la date (nuit − h) et pas encore annulées à cette date. C'est ce qu'un
   hôtelier voit dans son planning ce jour-là.

Part de l'occupation finale déjà réservée, en moyenne :

| Jours avant la nuit | 7 | 14 | 30 | 60 |
|---|---|---|---|---|
| Déjà réservé | 91,3 % | 87,1 % | 79,9 % | 66,8 % |

Il reste donc 9 % à 33 % de l'occupation à deviner. **C'est ce « reste à venir » que le modèle apprend.**

---

## Étape 4. Comparer les méthodes de prévision (`03_forecast.py`)

- **Découpage dans le temps**, jamais au hasard : apprentissage sur les nuits jusqu'au 28/02/2017, test sur
  les 184 nuits du 01/03 au 31/08/2017. Un découpage au hasard laisserait le modèle voir le futur.
- **Mesure** : MAPE, l'écart moyen entre prévu et réel, en % du réel. Moyenne des deux hôtels.

| Méthode | 7 j | 14 j | 30 j | 60 j | Moyenne |
|---------|-----|------|------|------|---------|
| Random Forest + réservations déjà enregistrées | **2,6** | **3,3** | **4,0** | **5,3** | **3,8** |
| XGBoost + réservations déjà enregistrées | 2,7 | 3,4 | 4,2 | 5,5 | 4,0 |
| Pick-up classique (déjà réservé + rattrapage moyen du jour de semaine) | 2,6 | 3,7 | 5,1 | 6,8 | 4,6 |
| Prophet (calendrier seul) | 6,0 | 6,0 | 6,0 | 6,0 | 6,0 |
| Base : même jour de semaine l'an dernier | 7,0 | 7,0 | 7,0 | 7,0 | 7,0 |
| XGBoost (calendrier seul) | 9,1 | 9,1 | 9,1 | 9,1 | 9,1 |
| Random Forest (calendrier seul) | 9,2 | 9,2 | 9,2 | 9,2 | 9,2 |

Ce que l'on en retient :

1. **Sans les réservations déjà enregistrées, aucun modèle ne fait bien mieux que « l'an dernier ».** Avec
   moins de deux ans d'historique, XGBoost et Random Forest sur le calendrier seul font même pire (9 %) :
   l'année 2017 a été plus pleine que 2016, et le calendrier ne le dit pas. Prophet, qui suit une tendance,
   fait 6 %.
2. **Les réservations déjà enregistrées sont l'information décisive** : on passe à 2,6 % à 7 jours.
3. **L'apprentissage automatique ajoute surtout de la valeur loin de la date** : à 60 jours, 5,3 % contre 6,8 %
   pour la méthode classique des hôteliers, soit 22 % d'erreur en moins. À 7 jours, ils font jeu égal.
4. Random Forest et XGBoost sont à 0,2 point l'un de l'autre.

Figures : `03_mape_by_horizon.png` et `03_actual_vs_forecast_resort_h30.png`. Sur la seconde, Prophet
surestime : à partir de mai, sa courbe reste bloquée à la capacité (184 chambres).

---

## Étape 5. Le modèle livré à l'application (`05_app_model.py`)

Pour servir à n'importe quel hôtel du groupe (18 à 300 chambres), le modèle apprend des **taux** et non des
nombres de chambres. Il apprend aussi un seul modèle pour tous les horizons de 1 à 60 jours.

- **Variables** : `horizon` (jours restants), `otb_rate` (part de la capacité déjà réservée), jour de la semaine,
  mois, semaine, position dans l'année (sinus et cosinus), week-end. Les jours fériés portugais sont écartés,
  car ils ne valent pas en Tunisie.
- **Cible** : taux d'occupation final de la nuit.
- **Test** (mêmes dates qu'à l'étape 4) :

| Horizon (jours) | 1 | 3 | 7 | 14 | 30 | 60 | Erreur moyenne (points d'occupation) |
|---|---|---|---|---|---|---|---|
| Random Forest | 1,2 % | 1,9 % | 2,5 % | 3,1 % | 4,2 % | 5,0 % | 2,75 |
| **XGBoost (livré)** | 1,5 % | 2,1 % | 2,5 % | 3,2 % | 4,2 % | 5,0 % | 2,85 |

**Choix : XGBoost.** Le Random Forest gagne de 0,1 point, mais son fichier pèse **14,6 Mo** contre
**0,5 Mo** pour XGBoost, avec la même erreur de 7 à 60 jours. Le modèle final est réentraîné sur toute la
période, puis enregistré dans `models/occupancy_pickup.joblib`, avec ses informations dans
`occupancy_pickup.json`. Le Random Forest est gardé à côté, hors git, pour comparaison.

---

## Étape 6. Prédire les annulations (`04_cancellation.py`), étudié mais pas livré

- **Découpage** : arrivées jusqu'au 31/12/2016 pour apprendre (78 589 réservations), arrivées 2017 pour
  tester (40 619 réservations, dont 38,7 % annulées).
- **Retiré** : tout ce qui n'est connu qu'après coup (statut final, chambre attribuée, modifications), ainsi
  que le pays et le type d'acompte (voir l'étape 1).

| Variables | Modèle | ROC AUC | PR AUC | Précision | Rappel |
|-----------|--------|---------|--------|-----------|--------|
| Complètes, sans fuite | Régression logistique | 0,797 | 0,732 | 0,594 | 0,743 |
| Complètes, sans fuite | Random Forest | 0,825 | 0,755 | 0,741 | 0,562 |
| Complètes, sans fuite | **XGBoost** | **0,829** | **0,776** | 0,750 | 0,564 |
| Celles de notre application | Régression logistique | 0,663 | 0,523 | 0,501 | 0,601 |
| Celles de notre application | Random Forest | 0,676 | 0,547 | 0,541 | 0,333 |
| Celles de notre application | XGBoost | 0,695 | 0,582 | 0,594 | 0,334 |
| Avec pays et acompte (fuite) | XGBoost | 0,871 | 0,825 | 0,785 | 0,608 |

Le modèle « avec fuite » montre ce qu'un tutoriel annoncerait. Il paraît meilleur, mais il triche.

**Pourquoi il n'est pas livré.** Notre application ne connaît pas le canal de vente, le segment, l'acompte ni les
demandes spéciales. Avec ce qu'elle connaît, l'AUC tombe à 0,695. Les probabilités restent assez honnêtes
(`04_calibration_app.csv` : 48 % prédit pour 48 % réel au milieu de l'échelle), mais trop peu de
réservations sont classées avec assurance pour décider d'une surréservation. **Le meilleur signal est
« annulations passées du client »** (`04_feature_importance_app.png`). Ce modèle deviendra utile quand les
réservations enregistreront l'acompte et le canal.

---

## Étape 7. Intégration dans l'application

- `gestion_hotel/forecast.py` charge le modèle une seule fois. Pour chaque nuit de demain à J+30, il compte
  les chambres déjà tenues (réservations réclamées, confirmées ou en cours, annulées exclues), puis demande au
  modèle le taux final. La prévision n'est jamais affichée sous ce qui est déjà réservé.
- **Fiche de l'hôtel** (onglet « Aperçu ») : graphique des 30 prochaines nuits. La partie foncée montre les
  chambres déjà réservées, la partie claire les réservations attendues. On y trouve aussi la moyenne à 7 et
  30 nuits, la nuit la plus chargée, une infobulle par nuit et la vue en tableau.
- **Tableau de bord du propriétaire** : colonne « Prévue 7 nuits » pour chaque hôtel.
- **Sans les bibliothèques ou sans le modèle**, `forecast()` renvoie `None` et rien ne s'affiche :
  l'application tourne toujours avec le seul `requirements.txt`.
- Tests : `gestion_hotel/test_forecast.py` (comptage des nuits, bornes de la prévision, page affichée).

---

## Étape 8. Limites, et la suite

1. **Les hôtels ne sont pas les mêmes.** Le modèle a appris sur deux hôtels portugais de 2015–2017 ; nos
   hôtels sont tunisiens. La forme du remplissage (combien arrive dans les derniers jours) est assez
   générale, mais les saisons diffèrent. **Dès qu'un hôtel a 12 mois de réservations, réentraîner
   `05_app_model.py` sur sa propre table `Reservation`** : il suffit de remplacer `load_clean()` par une
   lecture de la base.
2. La capacité des deux hôtels du jeu de données est estimée, pas connue.
3. Les données de démonstration (`seed_demo`) réservent peu au-delà de deux semaines. Les prévisions à 30 jours
   de la démonstration sont donc basses ; ce n'est pas le cas d'un vrai hôtel.
4. Suite logique : relier la prévision au planning de l'équipe et à la tarification. **Fait à l'étape 9**, sous forme de
   conseils ; une vraie tarification dynamique (idée C) demanderait encore des données sur la réaction aux prix.

---

## Étape 9. Les pages « Analyse IA » et le matching des candidats (`gestion_ia/`)

La prévision n'est utile que si elle aide à décider. Elle est donc reprise dans trois pages, une par rôle qui décide,
chacune dans la barre latérale, section **Analyse IA**. Chaque chiffre dit d'où il vient : **appris** (le modèle de
prévision), **calculé** (matching) ou **règle** (seuils réglables dans `gestion_ia/insights.py`).

| Page | Pour qui | Ce qu'elle montre |
|------|----------|-------------------|
| Vue du groupe (`/ia/groupe/`) | Super-administrateur | Occupation prévue de tous les hôtels (7 et 30 nuits, pondérée par chambre), chiffre d'affaires d'hébergement attendu, **décisions suggérées** triées par gravité, **contrôles automatiques** des hôtels à vérifier, marché de l'emploi (demandeurs et postes par métier, offres difficiles à pourvoir) |
| Prévisions et conseils (`/ia/hotels/`) | Propriétaire (et super-administrateur) | Prévision sur 30 nuits, **conseils de prix** par période, hébergement attendu, besoin en agents de ménage sur 14 jours, **arrivées à risque**, profils RH recommandés si l'hôtel n'a pas de RH |
| Équipe et recrutement (`/ia/equipe/`) | RH (et propriétaire) | Agents de ménage nécessaires et présents chaque jour, **avis sur chaque congé à valider**, contrats qui se terminent (renouveler ou non), **meilleurs candidats pour chaque offre** |
| Modèles et méthodes (`/ia/modeles/`) | Les trois | Fiche du modèle (données, variables, erreur par horizon), poids du matching, règles et limites |

Les pages du propriétaire et du RH sont écrites pour des lecteurs non techniques (`gestion_ia/advice.py`). On y trouve :
- la semaine en une phrase ;
- une liste « À faire » : chaque point a son bouton (publier une offre, accepter un congé, modifier les prix, appeler un client) ;
- le ménage en tuiles jour par jour ;
- des candidats notés en mots (« Excellent profil », de 1 à 5 points) avec une phrase d'explication.

Les pourcentages et les règles sont regroupés sous « Comment ces conseils sont calculés ? ».

### Matching candidats ↔ offres (`gestion_ia/matching.py`)

Un score de 0 à 100, détaillé critère par critère, pour un candidat du même métier que l'offre :

| Critère | Points | Calcul |
|---------|--------|--------|
| Compétences et expériences | 35 | Similarité **TF-IDF** (scikit-learn) entre l'offre (intitulé, description, profil recherché) et le profil (titre, compétences, langues, présentation, expériences). Le vocabulaire est appris sur toutes les offres et tous les profils, accents et mots vides retirés. Note pleine à partir d'une similarité cosinus de 0,30. Les mots communs les plus parlants sont affichés |
| Années d'expérience | 20 | Rapportées à celles demandées dans l'offre (« 3 ans »), sinon à 5 ans |
| Distance à l'hôtel | 15 | Distance réelle (formule de haversine) entre la ville du candidat et la position de l'hôtel ; pleine note sous 15 km, nulle à 150 km ; au moins 70 % si le candidat est prêt à déménager |
| Disponibilité | 15 | Pleine note s'il est disponible à la prise de poste, −1/60 par jour de retard |
| Salaire souhaité | 10 | Pleine note dans la fourchette ; au-dessus, la note baisse deux fois plus vite que l'écart |
| Profil complet | 5 | Taux de remplissage du profil |

Calibrage sur les données de démonstration : la similarité cosinus des meilleurs candidats va de 0,08 (chef de partie) à
0,37 (RH). Le meilleur candidat de chaque offre obtient entre 66 et 96, ce qui sépare bien les profils.

Où on le voit :
- dans chaque offre (badge sur chaque candidature, colonnes triées par score, « Profils recommandés » qui n'ont pas postulé) ;
- dans **Candidats** (« Classer pour une offre… ») ;
- sur la page d'une offre pour le candidat (« Votre compatibilité », détail du score) ;
- sur son tableau de bord (offres triées par compatibilité).

**Ce n'est pas un modèle entraîné** : aucune donnée ne dit encore quelles embauches ont réussi. Quand l'application
en aura (candidatures embauchées ou refusées, durée en poste), une régression logistique sur ces mêmes critères
pourra apprendre les poids à la place des valeurs choisies ici.

### Règles de décision (réglables)

- **Prix** : forte demande au-dessus de 90 % prévu (augmenter de 10 à 15 %), demande faible sous 45 % (promotion). Les nuits consécutives sont regroupées en périodes.
- **Ménage** : 15 chambres par agent et par jour (norme courante 13 à 16), un jour de repos par semaine, congés acceptés déduits.
- **Congés** : « Équipe insuffisante » si l'effectif restant tombe sous le besoin, « Période chargée » si l'hôtel est prévu au-dessus de 80 % et qu'un tiers de l'équipe du même métier serait absent. Au-delà de 60 jours, pas d'avis.
- **Arrivées à risque**, d'après l'étape 6 : les annulations passées sont le meilleur signal, puis le délai de réservation.
  - Points : 10 de base ; +40 par absence sans prévenir ; +15 par annulation (30 au plus) ; +15 si la réservation a été faite plus de 60 jours avant ; +10 si elle n'est pas confirmée ; −15 pour un client fidèle.
  - Seuils : risque moyen à partir de 35, élevé à partir de 55. Un seul signal ne suffit donc pas, sauf une absence.
  - Affichage : une ligne par client.
  - Sur la démonstration, 4 à 14 % des arrivées de la semaine sont signalées.
- **Hôtels à vérifier** (8 contrôles) :
  - description d'au moins 200 caractères ;
  - au moins 5 photos et 2 pièces justificatives ;
  - position en Tunisie, et à moins de 25 km de la ville déclarée ;
  - nom unique, téléphone tunisien, compte du propriétaire de plus d'un jour.

  Un score sur 100 aide le super-administrateur ; il ne décide pas à sa place.

### Données de démonstration rendues réalistes (`seed_demo`)

Les réservations de démonstration s'arrêtaient vers deux semaines : la prévision paraissait basse partout.

`future_stays()` simule maintenant le remplissage de chaque chambre sur 60 jours, au taux de l'hôtel. Il ne garde que la
part déjà réservée selon la courbe de l'étape 3 : 91 % à 7 jours, 87 % à 14, 80 % à 30, 67 % à 60.

`guest_history()` donne à environ 4 % des clients de la semaine des annulations ou absences passées.

Les deux fonctions ont leur propre générateur aléatoire : les chiffres du jour (arrivées, départs, demandes) ne changent pas.

Prévisions obtenues :

| Hôtel | 7 prochaines nuits | 30 prochaines nuits | Déjà réservé |
|---|---|---|---|
| Royal Hammamet Resort | 84 % | 81 % | 73 % |
| Ksar Tozeur Oasis | 76 % | 67 % | 56 % |
| Tabarka Corail & Pins | 71 % | 58 % | 46 % |

Tests : `gestion_ia/tests.py` (classement, critères, métier différent, recommandations, périodes, effectif, avis de
congé, risque, contrôles, chiffre d'affaires, accès par rôle, barre latérale, badges dans le recrutement).

---

## Refaire toute l'étude

```bash
pip install -r requirements-ml.txt
cd ml
python download_data.py      # 17 Mo, vérifié par SHA-256
python 01_explore.py         # profil et figures 01
python 02_occupancy.py       # nuits, occupation, réservations déjà enregistrées
python 03_forecast.py        # comparaison des méthodes (≈ 2 min)
python 04_cancellation.py    # étude des annulations (≈ 2 min)
python 05_app_model.py       # modèle livré à l'application
```

Graine aléatoire fixée à 42 : les chiffres ci-dessus se retrouvent à l'identique.
