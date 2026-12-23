# Grand Hôtel — Full review and redesign report

*Branch `refonte-roles-ui` · 23/12/2026 · 161 automated tests passing*

This report has four parts, newest first. **Part 4** (just below): AI pages for each decision-maker and candidate
matching. **Part 3**: recruitment, hotel validation and machine learning. **Part 2**: HR role, editable hotels, busy-hotel screens, client website, kitchen, events and demo
data. **Part 1** (further down): concept, roles, login, prices and the first redesign.

---

# Part 4 — AI pages and candidate matching

The forecast only helps if it changes a decision. So every role that decides now has its own **Analyse IA** page in
the sidebar:

| Page | For | What it shows |
|---|---|---|
| Vue du groupe | Super-admin | Expected occupancy of every hotel, expected room revenue, suggested decisions sorted by urgency, automatic checks on hotels waiting for validation, the job market by trade |
| Prévisions et conseils | Owner | 30-night forecast, price advice for busy or quiet periods, expected revenue, cleaners needed for 14 days, guests at risk of not showing up, RH candidates if the hotel has none |
| Équipe et recrutement | HR (and owner) | Cleaners needed vs present each day, an opinion on every leave request, contracts to renew or not, best candidates for every open job ad |
| Modèles et méthodes | All three | What computes each number, test errors, weights, rules and limits |

**Candidate matching** gives every candidate a score from 0 to 100 for a job ad, explained criterion by
criterion. The criteria:
- **text similarity** between the ad and the profile (TF-IDF, scikit-learn);
- **experience**;
- **real distance** to the hotel;
- **availability**;
- **salary**;
- **profile completeness**.

The score appears on every application (columns sorted by score), in "recommended profiles" who haven't applied yet,
in the candidate search, and to the candidate as "Votre compatibilité".

The owner and HR pages are written for non-technical readers: the week in one sentence ("the hotel will be well filled: about 252 rooms of 300 each night"), then a **to-do list** where each item has its button (publish an ad, accept or refuse a leave request, change prices, call a guest), day tiles for cleaning staff, and candidates rated in words ("Excellent profile") with one reason sentence. Figures and rules sit behind "How are these tips calculated?". Each figure says where it comes from. The forecast is learned (XGBoost); matching and advice are transparent, adjustable
rules. Details are in `ml/NOTES.md`, step 9.

To make the demo realistic, `seed_demo` now books the coming 60 nights the way real hotels fill up, following the
booking curve measured in the study, and gives a few guests a history of cancellations. Today's numbers (arrivals,
departures, requests) are unchanged.

**One HR per hotel is now a hard rule.** A database constraint allows at most one *active* HR per hotel, and every
entry point explains it:
- adding or editing an employee;
- the super-admin's account form;
- posting an HR job ad (also limited to one position);
- applying, sending an offer and accepting it;
- reactivating a former HR.

When an HR is hired, the hotel's other HR ads close, open HR applications are refused, other HR offers are cancelled,
and those candidates are notified.

166 tests pass, 17 of them new for this part.

---

# Part 3 — Recruitment, hotel validation, occupancy forecast

## 1. Staff hire themselves into the platform

Before, a receptionist or a chef could only exist if the HR person typed their account. Now the platform works
like a hotel job board (Indeed / LinkedIn Jobs practice):

| Step | Who | What happens |
|---|---|---|
| Sign up | Professional | `/inscription/pro/`: profession (reception, kitchen, housekeeping, HR) and city. The account has **no hotel and no access** to any hotel page |
| Profile | Professional | Headline, experience, skills, languages, availability, desired salary, photo, **CV (PDF, private)**, "open to work" switch, completeness bar |
| Offer | RH (or owner for an RH post) | Job offer: hotel, role, contract, salary range, start date, positions, deadline. Public at `/emplois/` |
| Apply | Professional | One application per offer, with a cover letter; can withdraw |
| Pipeline | Recruiter | Columns received → shortlisted → interview (date) → proposal → hired / not retained; private notes; the candidate is notified at each step |
| Talent pool | Recruiter | Every job seeker they may hire, with filters (profession, city, experience, available now) and CVs |
| Proposal | Recruiter | Position, contract, salary, hours, start date, **expiry date**. Can also be sent without any application |
| Accept | Professional | The account joins the hotel with that role; a contract and an employment record are created; other proposals are declined and other applications withdrawn |
| End of contract | RH | "Fin de contrat": the person leaves the hotel, becomes a job seeker again, and keeps their employment history and payslips |

**Who recruits whom:** the owner recruits the RH, and the RH recruits reception, kitchen and housekeeping
(`gestion_rh/recruitment.py`). An RH cannot hire an RH. A hotel that is not validated cannot recruit, and its
offers are hidden.

**Privacy:** CVs are stored outside the public media folder (`private_media/`). Only the candidate and the
recruiters who are allowed to hire them can download them; anyone else gets a 404.

## 2. Owners sign up, and the super-administrator checks the hotel is real

| Status | Meaning |
|---|---|
| Draft | Being written by the owner (the 3-step wizard, then the `Vérification` tab) |
| Pending | Sent for checking. Requirements: description of at least 80 characters, at least 3 photos, map position, at least one proof document (trade register, tourism licence, owner ID) |
| Changes requested / Refused | With the super-administrator's message (required). The owner fixes and sends again |
| Approved | Public, bookable, can recruit |
| Suspended | Taken offline, with a reason; can be reinstated |

Until it is approved, a hotel is invisible to clients (404, not in lists, cannot be booked). The owner can still
prepare it and see a preview. The super-administrator has a review queue (`Hôtels à vérifier`): photos, map,
documents, owner details, other hotels with the same name, and the decision buttons. Who decided, when and why
is recorded.

## 3. Machine learning: occupancy forecast (US26–US28)

The full step-by-step journal (data, cleaning, every model tried, numbers, choice, limits) is in
**`ml/NOTES.md`**. In short:

- **Data:** *Hotel booking demand* (Antonio, de Almeida & Nunes, 2019, CC BY 4.0): 119,390 real bookings
  from two hotels, 2015–2017.
- **Task:** predict how full each of the next 60 nights will be, from the bookings already on the books.
- **Compared, on March–August 2017 (never seen in training):** same day last year (7.0 % error), Prophet
  (6.0 %), the classic hotel "pick-up" method (4.6 %), Random Forest (3.8 %), XGBoost (4.0 %). At 60 days,
  machine learning makes 22 % less error than the classic method.
- **Shipped:** XGBoost (0.5 MB; the Random Forest is 0.1 point better but 30 times bigger). Errors: 2.5 % at
  7 days, 5 % at 60 days.
- **In the app:** a 30-night chart on each hotel's `Aperçu` tab (already booked, plus bookings still
  expected), and a `Prévue 7 nuits` column on the owner dashboard. Without the ML libraries the app still
  runs and hides the forecast.
- **Also studied, not shipped:** cancellation prediction. AUC 0.83 with the dataset's full fields, but only 0.70
  with what our app records. It becomes worth it once bookings store the deposit and the sales channel.

## 4. Tests

149 tests pass (`USE_SQLITE=1 python manage.py test`). Added in part 3:

- signups;
- hotel verification (checklist, private documents, every decision);
- the full hiring flow;
- who may recruit whom;
- applications and their rules;
- expired proposals;
- CV privacy and end of contract;
- the forecast;
- a job seeker added to the page crawler.

---

# Part 2 — HR, editable hotels, busy hotels, client site

## In 30 seconds

- **New role: Ressources humaines (RH), one per hotel.** The owner no longer handles staff and salaries himself.
  The RH creates staff accounts with their **contract**, prepares the **monthly payroll** (CNSS 9.18 % deducted
  automatically, pro rata for people who join or leave mid-month) and **approves leave**. The owner (admin)
  appoints the RH, oversees, and can still do everything himself if a hotel has no RH yet. This covers US14.
- **Every employee has "Mon espace":** contract, days of leave left, leave requests, payslips.
- **Hotels are editable after creation.** Before, only step 1 of the wizard could be changed: no way to change
  a price, add rooms, a meal plan or a pool. Now each hotel has tabs: *Aperçu et photos · Informations ·
  Chambres · Formules · Équipements et options*.
- **Amenities are structured** (Wi-Fi, 3 pools, private beach, spa, hammam, kids club…, each free or paid on
  site, with a count and a detail). **Meal plans say which meals are included.** **Each room type has a sheet**
  (beds, m², view, features, description).
- **Built for a full 300-room hotel:** every list is paginated and searchable; the front desk day is in tabs;
  a **room board** shows all rooms as coloured tiles; late arrivals can be marked **no-show**.
- **Client website redesigned and public:** browse hotels (filters by city, stars, amenities, price), a hotel
  page with photo mosaic, amenities, rooms, plans, events and today's menu, a page per room type. An account is
  only needed to book.
- **Events stand out** (poster photo, type, ticket-style cards, a featured event).
- **Kitchen made simple:** a weekly menu grid with "+" in each cell and "copy yesterday", stock cards with
  − / + buttons, a printable shopping list.
- **7 new demo hotels with real photos**, staff, contracts, payslips, leave, menus, stock and 1,100 bookings,
  rebuilt on any machine with `python manage.py seed_demo`.

## P2.1 Roles after this round

| Level | Role | Scope | Does |
|---|---|---|---|
| 1 | Super-admin | whole group | creates admins, sees everything |
| 2 | Admin (owner) | **his** hotels | configures hotels (rooms, prices, plans, amenities, photos), events; appoints the RH; oversees bookings, rooms, money, staff; can act as RH |
| 3 | RH | **one** hotel | staff accounts + contracts, payroll, leave, departures (deactivation) |
| 3 | Reception / Chef / Cleaner | **one** hotel | front desk / kitchen / housekeeping, plus "Mon espace" |
| 4 | Client | own stays | books, cancels before arrival, invoices |

Rules enforced in code and tests: an RH only manages reception, kitchen and housekeeping of **his** hotel
(never an admin, another RH or another hotel); an RH's own leave goes to the owner; a cleaner on approved leave
gets no cleaning jobs or reminders; nobody deletes an account that has history (bookings, invoices, payslips):
it is **deactivated** instead.

## P2.2 Logic audit: problems found → fix

| # | Problem | Risk | Fix |
|---|---|---|---|
| 1 | A finished hotel could not be edited (only step 1) | admin stuck with wrong prices / rooms forever | hotel tabs; rooms added or removed (only never-booked rooms are removed) |
| 2 | Room count on the hotel and real rooms diverged after adding/deleting rooms | wrong totals and occupancy | counts now read from the real rooms |
| 3 | A room's own price could differ from its type's price | walk-in price ≠ online price | a room always takes its type's price; changing a price keeps already-booked stays at the agreed price |
| 4 | Capacity per type was hard-coded (2/2/2/4) | family of 5 could not book | capacity set per room type (1–6), used by the booking form |
| 5 | No-shows stayed "expected" forever and blocked the room | rooms lost, false figures | status *Client absent (no-show)*: room freed, unpaid invoice removed |
| 6 | "Arrivals expected" counted every past arrival | dashboards inflated | arrivals = today; late arrivals counted apart |
| 7 | Deleting a user deleted his bookings and invoices (or crashed) | financial history lost | accounts with history are deactivated, never deleted |
| 8 | Lists loaded every row (reservations, invoices, clients, calendar) | unusable at 300 rooms | pagination everywhere, search and filters |
| 9 | Hotel pages required a client login | visitors could not choose a hotel | browsing is public; login only to book |
| 10 | Staff salaries/contracts did not exist (US14) | spec not covered | `gestion_rh` app: Contract, Payslip, Leave |
| 11 | A test wrote image files into the real `media/` folder | junk files | tests use a temporary folder (26 leaked files moved out) |

## P2.3 What changed (code)

- **New app `gestion_rh`**: `Contract` (type CDI/CDD/seasonal/internship, salary, hours, leave days),
  `Payslip` (base, bonus, overtime, deductions, CNSS 9.18 %, net, paid), `Leave` (annual, sick, unpaid; approved
  or refused; no overlap); pages Équipe, fiche employé, Paie, Congés, Mon espace, printable payslip.
- **`gestion_hotel`**: `HotelAmenity`, `RoomType`, `BookingPlan.board`, `Event.category` and `Event.image`,
  `Hotel.check_in_from / check_out_until`; hotel tabs (`manage_views.py`); public client pages; `seed_demo`.
- **`gestion_rooms`**: `NO_SHOW` status, room board and room page, reception day in tabs, searchable lists.
- **`gestion_repas`**: week planner, copy a day, stock − / + with limits, shopping list, more stock categories.
- **Shared**: pagination for every list, filters `tnd` (1 234,50 TND), `get_item`, `stars`; navigation per role.
- **UML** (`docs/uml/`): RH actor and package, staff space, no-show, kitchen planner; classes Contract,
  Payslip, Leave, HotelAmenity, RoomType and the new enumerations.

## P2.4 Tests

132 tests pass. New: `gestion_rh/tests.py` (scope of the RH, contract creation, payroll and CNSS, pro rata,
payslip privacy, leave flow and overlap, RH leave to owner, cleaner on leave), `gestion_hotel/test_manage.py`
(edit price and rooms, booked rooms never removed, amenities shown and filterable, plan meals, scope, no-show,
pagination, room board, stock limits, copy menu, public events, `seed_demo` on an empty database). The crawler
now also visits every page and form as an **RH** and as hotel staff.

## P2.5 Decisions to confirm with the team

1. **One RH per hotel**, and the owner can still act as RH (chosen by Ayham).
2. **Payroll** deducts the employee CNSS (9.18 %); income tax (IRPP) is not computed yet.
3. **Chefs don't set dish prices**: menu dishes are included in the meal plan (yossr's choice, kept).
4. **Browsing is public**; only booking needs a client account.
5. **Accounts with history are deactivated, never deleted.**

## P2.6 Demo data and photos

`python manage.py seed_demo` creates 7 hotels (Hammamet 300 rooms, Djerba, Tozeur, Tunis medina, Sidi Bou Saïd,
Tabarka, Monastir), 50 photos from Wikimedia Commons (free licences, credited in `demo/photos/CREDITS.md`),
staff with contracts, last month's payslips, leave, menus, stock, 420 clients and about 1,100 bookings.
Accounts: **`docs/COMPTES_DEMO.md`**.

---

# Part 1 — First review and redesign

## In 30 seconds

- **The idea was unclear.** The home page sold *one* 5-star hotel, but the app manages *several* hotels, each with its own staff. **Now:** Grand Hôtel is a **hotel group**. Guests book in any of its hotels, and each hotel's staff only see that hotel.
- **The roles leaked.** Chefs and cleaners saw **every hotel's** menus, stock and cleaning jobs. Admins could see **other admins'** bookings. **Now:** a clear 4-level hierarchy, enforced everywhere and covered by tests.
- **Login was confusing.** There were 5 separate login pages, and you had to pick the right one or get an error. Guests needed an `@booking.com` email. **Now:** **one login** for everyone, any email address, and each person lands in their own space.
- **Prices were wrong.** In a 2-room booking, every room was charged for every guest: a family of 4 paid for 8 people. **Now:** each room is priced per night, and the hotel's meal plans (half board, etc.) are actually used.
- **The UI looked AI-generated:** typewriter text, animated counters, gold gradients, a marquee strip, sections blank until you scrolled. **Now:** a calm, consistent design. Guests get a website and staff get a back-office.

---

## 1. What the project is (after the redesign)

> **Grand Hôtel** is a hotel group in Tunisia. Guests book rooms online in any hotel of the group. Each hotel runs its own front desk, kitchen and housekeeping from a back-office.

| Who | Uses | Sees |
|---|---|---|
| Visitor (not logged in) | Public website | Hotels, prices, upcoming events |
| Client | Website (menu at the top) | Their stays, invoices, menus and events |
| Receptionist / Chef / Cleaner | Back-office (menu on the left) | **Only their hotel** |
| Admin | Back-office | **Only the hotels they own** |
| Super-admin | Back-office | The whole group |

---

## 2. Roles and hierarchy

```
Super-admin (the group)            creates admins, sees everything
   └─ Admin (hotel director)       owns hotels, creates THEIR staff, sees THEIR hotels
        └─ Hotel staff             attached to ONE hotel (required)
             ├─ Receptionist        bookings, check-in/out, clients, invoices, calendar
             ├─ Chef                menus, kitchen stock
             └─ Cleaner             rooms to clean
Client                              self-registers, books, pays, cancels before arrival
```

**Missing roles?** We don't need a new one. The spec's 5 actors cover the work. What was missing was:
- an explicit **super-admin** level (it existed in the code but was invisible);
- the rule that **every** staff member belongs to a hotel (only receptionists did before).

---

## 3. Problems found → what we did

### 3.1 Concept and access

| # | Problem | Fix |
|---|---|---|
| 1 | Home page said "one 5-star hotel"; the app managed several hotels | Home page now presents the **group**: its hotels with real photos, prices and cities |
| 2 | 5 login pages ("Espace Client / Admin / Réception / Nettoyage / Cuisine"); logging in on the wrong one gave an error | **One login page** `/connexion/` that sends each role to its space. Old `/espace/...` links redirect to it |
| 3 | Staff login buttons shown to the public on the home page | Removed. Staff use the same login (footer link "Espace personnel") |
| 4 | Clients needed an `@booking.com` email and staff `@service.com`; the role was guessed from the email | Removed. Any email works. **The role is set by whoever creates the account** |
| 5 | Public FAQ explained which emails staff and admins use | Removed |
| 6 | No limit on login attempts (SEC-05) | **Locked for 15 min after 5 failed attempts** |
| 7 | Nobody could change their own name, phone or password | New **"Mon compte"** page for every role (email and CIN stay locked) |
| 8 | After signing up, the client had to log in again | Signup logs the client in and takes them to the hotels |

### 3.2 Roles and data scope (BUG-15 and others)

| # | Problem | Fix |
|---|---|---|
| 9 | Menus, kitchen stock and events belonged to **no hotel**, so every chef saw every hotel's kitchen | `Menu`, `StockProduct` and `Event` now have a **hotel**. The chef only sees and edits their own hotel's |
| 10 | Chefs and cleaners had no hotel; the admin form even **erased** it | All staff (receptionist, chef, cleaner) **must** have a hotel |
| 11 | Cleaners saw cleaning jobs and got notifications from **all** hotels | Cleaners only see and hear about their own hotel's rooms |
| 12 | "Room cleaned" notifications went to receptionists of all hotels | Only that hotel's receptionists |
| 13 | An admin could open, edit or cancel **another admin's** bookings, invoices and rooms | Admins are limited to their own hotels everywhere (lists, actions, forms) |
| 14 | An admin saw **every user** of the platform | Admins see and manage **their staff only**. The super-admin sees everyone |
| 15 | An admin could create clients and give accounts any role | Admins create **staff only**; clients sign up themselves. Only the super-admin creates admins |
| 16 | Staff without a hotel saw empty pages or other hotels' data | Clear page: "Aucun hôtel assigné — ask your admin" |

### 3.3 Business logic

| # | Problem | Fix |
|---|---|---|
| 17 | **BUG-01:** each room charged for **all** guests (4 people in 2 rooms = 8 people paid) | Room price is **per room per night**. Only "per person" extras use the number of guests |
| 18 | Meal plans (half board…) were set up in the hotel wizard but **never used** when booking | The client picks a plan; its supplement is added per room per night and saved on the booking |
| 19 | A client could cancel a stay **after it started** or **after paying** | Online cancellation only **before the arrival date** and **while unpaid**; otherwise "contact the front desk" |
| 20 | Unclear wording: "Réservations réclamées" | Renamed **"Demandes à traiter"** (requests to handle) everywhere |
| 21 | Admin dashboard showed raw counts (users, VIP rooms…) with no use | One row per hotel: **occupancy, guests in house, arrivals, pending requests, money collected this month, staff** |

### 3.4 UI and UX

| Before | After |
|---|---|
| Clients used the same dark admin sidebar as staff | Clients get a **website** with a top menu; staff get a light **back-office** with a side menu |
| Typewriter headline, gold particles, animated counters, marquee strip, "pulse" button | Removed. Static, readable content |
| Sections invisible until you scroll ("reveal" animation) | Everything visible straight away |
| Gold gradient buttons, glass buttons, navy gradient banners | One accent colour (Sidi Bou Saïd blue), plain surfaces, thin borders |
| Logo: gradient tile with a star | Flat logo: a **Tunisian door arch** in one colour |
| Same grey number tiles + "Accès rapide" duplicating the menu | Each dashboard shows the role's **real work for today** |
| Emoji in messages (bells, alarm clocks) | Removed; one icon set |
| Room numbers as plain text | **Brass key tags** (the design's signature), wherever a room appears |
| Sidebar showed only the role | Shows **role + hotel** ("Réceptionniste · Sea Palace") with menu sections |
| Calendar with heavy blue boxes | Soft status colours, thin "today" lines |
| Login: big card on a blurry gradient | Split page: a real hotel photo + a simple form |
| Mobile: sidebar stacked on top of content | Sidebar slides in from a menu button |

**Design direction:** Mediterranean hotel. Whitewashed walls (light neutral greys), Sidi Bou Saïd blue for actions, brass for room key tags. Fonts: *Instrument Sans* for the interface, *Newsreader* for big public headings, *JetBrains Mono* for room numbers.

Screenshots: `docs/refonte/avant_*.png` (before) and `docs/refonte/apres_*.png` (after).

---

## 4. What changed in the code

| Area | Files |
|---|---|
| Roles and accounts | `account/models.py` (hierarchy helpers, no email domains), `account/forms.py` (client signup, staff form, profile form), `account/views.py` (single login, throttling, signup, profile, dashboards, user scope), `account/decorators.py` (`hotel_staff_required`), `account/context_processors.py` (menus per role, layout choice) |
| Hotel scope | `gestion_hotel/models.py` + `gestion_repas/models.py` (hotel on Event, Menu, StockProduct), `gestion_repas/views.py`, `gestion_hotel/views.py`, `gestion_rooms/views.py`, `services.py`, `forms.py`, `reception_forms.py` |
| Pricing and meal plans | `gestion_hotel/pricing.py`, `booking.py`, `client_views.py`, `gestion_rooms/models.py` (`Booking.plan`), `templates/hotels/client_book.html` |
| Migrations | `gestion_hotel 0008`, `gestion_repas 0005`, `gestion_rooms 0008`. Existing menus, stock and events are attached to the first hotel automatically |
| UI | `static/site.css` (new design system), `static/site.js`, `templates/shells/` (2 layouts), `templates/home.html`, `templates/account/*`, `templates/dashboards/*`, client pages, new logo |
| Docs | `README.md`, UML diagrams (`docs/uml/`), this report |

**Removed:** `account/spaces.py`, `templates/account/espace.html`, the old signup template, the `ALLOW_STAFF_SIGNUP` setting.

---

## 5. Tests

**105 automated tests, all passing.** New ones cover:
- one hotel's chef can't see or edit another hotel's kitchen;
- cleaners only see and hear about their own hotel;
- admins can't reach other admins' bookings, events or staff;
- public signup always creates a client, even if the form is tampered with;
- login is locked after 5 failures;
- the meal-plan supplement is added to the price;
- clients can't cancel a stay that has started or is paid;
- every user can edit their profile but not their email.

The robot test (`account/test_crawl.py`) opens **every page and button for every role** and fails on any crash.

---

## 6. Decisions to confirm with the team

1. **Email domains removed** (`@booking.com` / `@service.com` / `@admin.com`). They gave no security and blocked real guests.
2. **A room costs the same whatever the number of guests** (capacity is still checked). If the team prefers per-person prices, the formula needs a per-room guest split.
3. **Online cancellation** only before arrival and while unpaid.
4. **Admins can't create clients** (clients sign up, or the front desk creates them at the counter).

---

## 7. Still missing (backlog, in order)

| Priority | Item | Backlog |
|---|---|---|
| 1 | Online payment | US06 |
| ✓ | Staff services and salaries — **done in part 2 (RH role)** | US14 |
| 3 | Equipment stock + low-stock alert to the admin | US17, US18 |
| 4 | Promotions and promo codes | US15, US24 |
| 5 | Real statistics (occupancy and revenue over time, charts) | US19 |
| 6 | AI bracelet, reviews and moderation | US20–22 |
| ✓ | Occupancy prediction (Random Forest, XGBoost, Prophet) — **done in part 3** | US26–28 |
| ✓ | **No-show handling** — **done in part 2** | new |
| — | **Event sign-up:** clients can see events but not register (capacity not enforced) | new |
| — | **Income tax (IRPP) on payslips** | new |
| — | **Production settings:** `DEBUG`, secret key, database password still in `settings.py` | SEC-06 |

---

## 8. Demo accounts

See **`docs/COMPTES_DEMO.md`** (one account per role, the same on every machine after `seed_demo`).
Everyone logs in at **http://127.0.0.1:8000/connexion/**.
