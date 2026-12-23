# Demo accounts

The demo database is built by one command, on any machine:

```bash
USE_SQLITE=1 python manage.py migrate
USE_SQLITE=1 python manage.py seed_demo        # add --fresh to rebuild the demo hotels from scratch
USE_SQLITE=1 python manage.py runserver
```

Then open http://127.0.0.1:8000 and log in at `/connexion/` with the e-mail **or** the CIN.

**Password for every account below:** `Passw0rd!x`

These are test accounts for a local demo database only. Change every password (or don't seed) before any
public deployment.

## The accounts to try (same on every machine)

| Role | E-mail | What you see |
|---|---|---|
| Super-administrator | `admin@admin.com` | The whole group: every hotel, every account (`Tous les comptes`) |
| Administrator (owner) | `gerant@service.com` | Owns Royal Hammamet Resort (300 rooms), Djerba Lagoon Club, Ksar Tozeur Oasis |
| Administrator (owner) | `leila@service.com` | Owns Dar El Medina, Villa Sidi Bou Blue, Tabarka Corail & Pins, Monastir Marina Suites |
| HR (RH) | `rh.royal@service.com` | Staff, contracts, payroll and leave of the Royal Hammamet Resort |
| Receptionist | `reception1.royal@service.com` | A full hotel: 235 guests in house, 24 arrivals, 71 departures, 36 requests |
| Chef | `chef1.royal@service.com` | Week menu planner, stock with − / + buttons, shopping list |
| Cleaner | `menage1.royal@service.com` | Rooms to clean in the Royal Hammamet Resort |
| Client | `client@mail.tn` | Amel Ben Salah: an upcoming family stay at the Royal, a past stay in Djerba |
| Visitor | *(no account)* | Browse every hotel, room and event, and the job offers (`Emplois`), without logging in |
| Owner waiting for validation | `proprio@service.com` | Sami Ben Youssef: Hôtel Les Jasmins (Nabeul) is sent for checking, not public yet |
| Job seeker (chef) | `chef.libre@pro.tn` | No hotel yet: job offers, applications, and a job proposal from the Royal waiting for an answer |
| Job seeker (reception) | `reception.libre@pro.tn` | No hotel yet: can apply to the night receptionist offer |
| Job seeker (housekeeping) | `menage.libre@pro.tn` | No hotel yet |
| Job seeker (HR) | `rh.libre@pro.tn` | No hotel yet: only an owner can hire an HR person (the Tabarka hotel has none) |

Every hotel has the same set of staff accounts, built as `<job><n>.<hotel>@service.com`:

| Hotel | Code | Rooms | Owner |
|---|---|---|---|
| Royal Hammamet Resort | `royal` | 300 | gerant |
| Djerba Lagoon Club | `djerba` | 120 | gerant |
| Ksar Tozeur Oasis | `tozeur` | 60 | gerant |
| Dar El Medina (Tunis) | `medina` | 18 | leila |
| Villa Sidi Bou Blue | `sbs` | 40 | leila |
| Tabarka Corail & Pins | `tabarka` | 80 | leila |
| Monastir Marina Suites | `monastir` | 60 | leila |

- HR: `rh.<code>@service.com`
- Reception: `reception1.<code>@service.com`, `reception2.<code>@service.com` (the Royal has 1 to 4)
- Kitchen: `chef1.<code>@service.com` (the Royal also has `chef2`)
- Housekeeping: `menage1.<code>@service.com` … (the Royal has 1 to 8)

Example: the receptionist of the riad in Tunis is `reception1.medina@service.com`.

About 420 more clients exist (`…@mail.tn`) so the hotels look busy.

## Good demo order (10 minutes)

1. **Visitor**: home page → a hotel (photos, amenities, rooms, plans, events) → a room → `Événements`.
2. **client@mail.tn**: the next stay on the dashboard, book a room, invoices.
3. **reception1.royal**: `Arrivées et départs` (tabs, search), `Tableau des chambres` (300 rooms at a glance),
   a late guest → `Client absent`.
4. **chef1.royal**: `Menu de la semaine`, `Stock` (− / +), `Liste de courses`.
5. **rh.royal**: dashboard, `Congés` (approve a request), `Paie` → `Préparer les fiches` → `Tout marquer payé`.
6. **menage1.royal** (or any staff member): `Mon espace` → ask for leave → see it arrive at the HR person.
7. **gerant**: overview of the 3 hotels, `Mes hôtels` → Royal → tabs `Chambres` / `Équipements et options`.
   The `Aperçu` tab shows the occupancy forecast for the next 30 nights (machine learning, see `ml/NOTES.md`).
8. **rh.royal**: `Offres d'emploi` → an offer → move candidates across the columns → `Proposer le poste`;
   `Candidats` (filters, CVs).
9. **chef.libre@pro.tn**: only the job search is visible; `Propositions reçues` → accept → the account becomes
   a chef of the Royal (kitchen pages appear).
10. **proprio@service.com** then **admin@admin.com**: the owner's `Vérification` tab (checklist, map,
    documents), then the super-administrator's `Hôtels à vérifier` → `Valider`.
11. **AI pages** (sidebar section `Analyse IA`): **admin@admin.com** → `Vue du groupe` (suggested decisions for
    the whole group); **leila@service.com** → `Prévisions et conseils` → Villa Sidi Bou Blue (price advice, guests
    at risk); **rh.royal@service.com** → `Équipe et recrutement` (cleaners needed vs present, advice on leave
    requests, best candidates per job ad). In any job ad, candidates now carry a match score.

## Extra accounts that exist only on Ayham's machine

The older demo database also has the Sea Palace and Mountain Lodge hotels with `salma@service.com`,
`nour@service.com`, `omar@service.com`, `chef@service.com`, `clean@service.com`, `rh@service.com`,
`ali@booking.com` (same password). `sans@service.com` is a receptionist with no hotel, to show that page.
