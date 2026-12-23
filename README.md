# Grand Hôtel — système de gestion d'hôtel

Application web Django + PostgreSQL qui centralise la gestion d'un ou plusieurs hôtels : réservations en ligne,
réception, factures, ménage, cuisine et administration. Projet de groupe 2026/2027 (méthode Scrum, voir
`docs/jira_backlog.csv`).

## L'idée

**Grand Hôtel est un groupe hôtelier** qui exploite plusieurs hôtels en Tunisie. Les clients réservent en ligne dans
n'importe quel hôtel du groupe ; chaque hôtel a sa propre équipe (RH, réception, cuisine, ménage) qui ne voit
que **son** hôtel. Le propriétaire (administrateur) configure ses hôtels et supervise ; le RH gère le personnel.

## Rôles (du plus large au plus restreint)

| Rôle | Périmètre | Ce qu'il fait |
|---|---|---|
| Super-administrateur | Tout le groupe | Vérifie et valide les hôtels proposés par les propriétaires (`Hôtels à vérifier`), voit tous les hôtels et tous les comptes (`createsuperuser`) |
| Administrateur (propriétaire) | **Ses** hôtels | S'inscrit lui-même, crée ses hôtels (photos, position, pièces justificatives) et les envoie en vérification ; une fois validés : chambres, prix, formules, événements ; **recrute son RH** ; suit occupation, prévision et encaissements |
| Ressources humaines (RH) | **Son** hôtel (un seul RH par hôtel) | **Recrute** réception, cuisine et ménage (offres d'emploi, candidatures, propositions) ; contrats, paie du mois (CNSS 9,18 %), congés, fins de contrat |
| Réceptionniste | **Son** hôtel | Demandes, réservations, check-in / check-out, clients, factures, calendrier, ménage |
| Chef cuisinier | **Son** hôtel | Menu de la semaine (grille), menu du jour, stock (− / +), liste de courses |
| Agent de nettoyage | **Son** hôtel | Chambres à nettoyer, chambre nettoyée, rappels |
| Client | Ses séjours | Réserve, annule avant l'arrivée, suit ses factures (parcourir les hôtels ne demande pas de compte) |

Tout employé (RH, réception, cuisine, ménage) a **Mon espace** : son contrat, ses jours de congé restants, ses
demandes de congé et ses fiches de paie.

- **Une seule page de connexion** (`/connexion/`), par **e-mail ou CIN** : chacun arrive dans son espace.
  Les anciennes adresses `/espace/<rôle>/` y mènent aussi. Après 5 échecs, la connexion est bloquée 15 minutes.
- **Trois inscriptions publiques** : client (`/inscription/`), professionnel de l'hôtellerie
  (`/inscription/pro/` : réceptionniste, cuisinier, agent de ménage ou RH) et propriétaire
  (`/inscription/proprietaire/`).
- **Un professionnel sans hôtel ne voit que la recherche d'emploi** : offres, candidatures, propositions reçues,
  son profil et son CV. Il rejoint un hôtel en acceptant une proposition ; à la fin de son contrat, il redevient
  demandeur d'emploi et garde l'historique de ses postes et de ses fiches de paie.
- **Deux mises en page** : les clients restent sur le site (menu en haut) ; le personnel a un back-office
  (menu à gauche) qui affiche son rôle et son hôtel.
- **Mon compte** : chacun modifie son nom, son téléphone et son mot de passe.

## Installation

```bash
python -m venv venv
venv\Scripts\activate            # Windows  (Linux/macOS : source venv/bin/activate)
pip install -r requirements.txt
```

### Base de données

Par défaut l'application utilise PostgreSQL. Les valeurs par défaut sont dans `hotel/settings.py`
(base `hoteldb`, utilisateur `postgres`, hôte `localhost`, **port `5433`**). Adaptez-les à votre machine avec
des variables d'environnement plutôt qu'en modifiant le fichier :

| Variable | Rôle |
|---|---|
| `DB_NAME` | nom de la base (défaut `hoteldb`) |
| `DB_USER` | utilisateur PostgreSQL |
| `DB_PASSWORD` | mot de passe PostgreSQL |
| `DB_HOST` | hôte (défaut `localhost`) |
| `DB_PORT` | port (défaut `5433` ; l'installation standard de PostgreSQL utilise `5432`) |

```bash
psql -U postgres -c "CREATE DATABASE hoteldb;"
```

Pour essayer rapidement sans PostgreSQL, utilisez SQLite : `USE_SQLITE=1`
(PowerShell : `$env:USE_SQLITE="1"`).

### Lancer

```bash
python manage.py migrate
python manage.py seed_demo            # base de démonstration : 7 hôtels, photos, personnel, clients, séjours
python manage.py runserver
```

Ouvrir <http://127.0.0.1:8000/>. Les comptes de démonstration (un par rôle) sont dans `docs/COMPTES_DEMO.md`.
Sans données de démo : `python manage.py createsuperuser` crée le super-administrateur du groupe.
Les photos de démonstration (`demo/photos/`) viennent de Wikimedia Commons, voir `demo/photos/CREDITS.md`.

### Tests

```bash
python manage.py test                 # avec SQLite : USE_SQLITE=1 python manage.py test
```

`account/test_crawl.py` parcourt l'application avec chaque rôle : il ouvre toutes les pages atteignables et
envoie chaque formulaire / bouton, et échoue si une page plante, affiche du code de gabarit brut ou du texte mal
encodé. `account/test_security.py` rejoue les failles corrigées (inscription admin, prise de contrôle de comptes,
XSS, factures payées modifiées…).

## Démarrage typique

1. L'administrateur se connecte et crée un hôtel (**Mes hôtels → Nouvel hôtel**) : informations, chambres et
   photos, puis tarifs et services. Les chambres sont générées automatiquement. Ensuite, la fiche de l'hôtel
   (onglets Chambres, Formules, Équipements et options) reste modifiable à tout moment.
2. Dans **Équipe**, il nomme le RH de l'hôtel ; le RH crée ensuite les réceptionnistes, chefs et agents de
   nettoyage avec leur contrat.
3. Les clients créent un compte (`/inscription/`), choisissent un hôtel, une formule et envoient une demande.
4. Les réceptionnistes de cet hôtel confirment ou refusent la demande, puis gèrent le séjour.

## Espace réceptionniste

Chaque hôtel a ses propres réceptionnistes (un ou plusieurs) ; un réceptionniste ne voit **que** son hôtel.
Sans hôtel assigné, il voit un message lui demandant de contacter l'administrateur.

| Page | Contenu |
|---|---|
| **Aujourd'hui** | Onglets Arrivées du jour / En retard / Départs / En séjour, avec recherche et pagination ; check-in, check-out, « Client absent » (no-show) en un clic |
| **Demandes à traiter** | Demandes des clients : *Confirmer* (factures émises, client prévenu) ou *Refuser* |
| **Toutes les réservations** | Recherche (client, CIN, chambre, n°), filtres par période et statut, 25 par page ; check-in, check-out, annulation, modification |
| **Réservation au comptoir** | Client existant (CIN ou e-mail) ou nouveau client ; réservation confirmée + facture, check-in immédiat possible |
| **Calendrier des chambres** | Grille chambre × jour sur 14 jours ; cliquer une case libre pré-remplit une réservation |
| **Clients** | Recherche, fiche client avec historique des séjours dans l'hôtel, montant restant à payer, modification du profil |
| **Factures de paiement** | Encaissement avec le mode de paiement (espèces, carte, virement) ; facture imprimable regroupant toutes les chambres d'une demande |
| **Tableau des chambres** | Toutes les chambres en tuiles colorées (libre, arrivée, occupée, départ, à nettoyer, maintenance), compteurs cliquables ; fiche de chaque chambre |
| **Planifier un nettoyage** | Tâches de ménage des chambres de l'hôtel |

Règles :

- Une chambre ne peut pas être réservée deux fois sur des dates qui se chevauchent.
- Modifier une réservation met à jour sa facture si elle n'est pas encore payée ; une facture payée n'est plus modifiée.
- Pendant un séjour en cours, seule la date de départ peut changer.
- Annuler une réservation supprime sa facture impayée.
- Un client créé au comptoir définit son mot de passe avec **Mot de passe oublié**.
- Check-in seulement à partir de la date d'arrivée ; au check-out, une facture impayée est signalée.
- Une chambre occupée par un client ne peut pas être passée en « Disponible » ou « Maintenance ».
- Les factures payées ne sont plus modifiables ; seul l'administrateur peut supprimer une réservation.
- La réception modifie le nom et le téléphone d'un client, jamais son e-mail (qui sert à réinitialiser le mot de passe).

## Autres fonctions

- **Mot de passe oublié** en 3 étapes : CIN + e-mail, code à 6 chiffres (10 min, 5 essais), nouveau mot de passe.
  En développement, le code s'affiche dans la console du serveur.
- **Rappels de nettoyage** : envoyés à chaque visite de l'agent et toutes les 60 s dans le navigateur. Pour les
  envoyer sans page ouverte, planifier chaque minute `python manage.py send_cleaning_reminders`.
- **Prix d'une réservation** : chaque chambre est facturée à la nuit (prix du type + supplément de la formule),
  plus les services choisis (par séjour, par nuit ou par personne payante ; enfants de moins de 11 ans gratuits).
- **Annulation par le client** : possible jusqu'à la veille de l'arrivée, tant que la facture n'est pas payée.
- **Recrutement** : le propriétaire recrute le RH, le RH recrute le reste de l'équipe. Offres d'emploi publiques
  (`/emplois/`), suivi des candidatures en colonnes (reçues → présélection → entretien → proposition →
  embauché), base des candidats avec filtres, proposition d'embauche directe (salaire, contrat, date limite).
  Les CV ne sont pas publics : seuls le candidat et les recruteurs qui peuvent l'embaucher les ouvrent.
- **Vérification des hôtels** : un hôtel n'est visible et réservable qu'après validation du super-administrateur
  (au moins 3 photos, description, position sur la carte, une pièce justificative). Il peut valider, demander
  des modifications, refuser ou suspendre ; les pièces sont stockées hors du dossier public (`private_media/`).
- **Prévision d'occupation par apprentissage automatique** : sur la fiche de chaque hôtel (30 prochaines
  nuits) et sur le tableau de bord du propriétaire. Étude complète dans `ml/NOTES.md` ; bibliothèques
  facultatives : `pip install -r requirements-ml.txt`.
- **Analyse IA** (section de la barre latérale), une page par rôle qui décide :
  - le super-administrateur voit le groupe : prévisions, décisions suggérées, contrôles automatiques des hôtels à vérifier, marché de l'emploi ;
  - le propriétaire voit ses hôtels : conseils de prix, chiffre d'affaires attendu, effectif de ménage, arrivées à risque ;
  - le RH voit son équipe : besoin en personnel, avis sur chaque congé, contrats à renouveler, meilleurs candidats.
- **Matching candidats ↔ offres** : chaque candidat reçoit un score de 0 à 100, expliqué. Il combine :
  - une similarité TF-IDF des textes ;
  - l'expérience, la distance à l'hôtel, la disponibilité, le salaire.

  Le score apparaît dans les candidatures, la recherche de candidats et l'espace du demandeur d'emploi.
- Le rapport complet de la refonte (logique, rôles, interface) est dans `docs/RAPPORT_REFONTE.md`.

## Personnalisation

Remplacez `static/videos/hero.mp4` et `static/videos/visite.mp4` par vos vidéos (mêmes noms),
`static/img/logo.svg` par votre logo, et le nom de l'hôtel dans `HOTEL_NAME` (`hotel/settings.py`).
Bootstrap 5 et Bootstrap Icons sont inclus en local.

## Structure

| Dossier | Contenu |
|---|---|
| `account/` | Utilisateurs, rôles, connexion, mot de passe oublié, tableaux de bord, notifications |
| `gestion_hotel/` | Hôtels (assistant 3 étapes), services, formules, réservation client, calcul des prix, événements |
| `gestion_rooms/` | Chambres, réservations, factures, ménage, espace réceptionniste (`reception_views.py`) |
| `gestion_repas/` | Menus (jour, semaine), stock de la cuisine, liste de courses |
| `gestion_rh/` | Ressources humaines : contrats, fiches de paie, congés, « Mon espace », recrutement (`recruitment.py`, `recruit_views.py`) |
| `ml/` | Étude d'apprentissage automatique (prévision d'occupation) : scripts, rapports, modèle livré |
| `gestion_ia/` | Pages « Analyse IA » (groupe, propriétaire, RH, modèles), conseils (`insights.py`), matching (`matching.py`) |
| `demo/photos/` | Photos de démonstration (licences libres) utilisées par `seed_demo` |
| `gestion_equipments/` | Stock d'équipements (à venir) |
| `templates/`, `static/` | Gabarits HTML et ressources |
| `docs/jira_backlog.csv` | Backlog importable dans Jira (epics, user stories US01–US28, sprints, bugs) |
