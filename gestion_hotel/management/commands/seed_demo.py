"""python manage.py seed_demo [--fresh]

Remplit la base de démonstration : 7 hôtels (dont un resort de 300 chambres presque plein), leurs photos,
chambres, équipements, formules, événements, personnel (RH, réception, cuisine, ménage) avec contrats,
congés et fiches de paie, menus de la semaine, stock, ~260 clients et leurs réservations.

Relançable : un hôtel déjà présent n'est pas recréé. --fresh supprime d'abord les hôtels de démo.
Tous les comptes créés ont le mot de passe de démonstration indiqué dans docs/COMPTES_DEMO.md.
"""
import random
import unicodedata
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from gestion_hotel.models import BookingPlan, Event, Hotel, HotelAmenity, HotelImage, HotelService, RoomType
from gestion_repas.models import Menu, StockProduct
from gestion_hotel.models import HotelDocument
from gestion_rh.models import (Application, Contract, Employment, Experience, JobOffer, JobProposal, Leave, Payslip,
                               StaffProfile, month_end, month_start)
from gestion_rooms.models import Booking, CleaningTask, Invoice, Reservation, Room

from .demo_data import (CITIES, DISHES, EXISTING, FIRST_NAMES, HOTELS, LAST_NAMES, OFFERS, PENDING_HOTEL,
                        POSITIONS, SEEKER_TITLES, SEEKERS, STOCK)

User = get_user_model()
DEMO_PASSWORD = 'Passw0rd!x'           # mot de passe de démonstration (base locale uniquement)
PREFIX = {'normal': 'N', 'vip': 'V', 'couple': 'C', 'family': 'F'}
ROLE_SLUG = {'rh': 'rh', 'receptionist': 'reception', 'chef': 'chef', 'cleaner': 'menage'}


def ascii_slug(text):
    t = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()
    return ''.join(c for c in t if c.isalnum())


class Command(BaseCommand):
    help = 'Remplit la base de démonstration (hôtels, photos, personnel, clients, réservations).'

    def add_arguments(self, parser):
        parser.add_argument('--fresh', action='store_true', help='Supprime puis recrée les hôtels de démonstration.')

    # ------------------------------------------------------------------ outils
    def photo(self, key):
        """Copie la photo dans MEDIA une seule fois et renvoie son nom de stockage."""
        if key not in self.stored:
            name = f'demo/{key}.jpg'
            if not default_storage.exists(name):
                with open(self.photos / f'{key}.jpg', 'rb') as fh:
                    name = default_storage.save(name, File(fh))
            self.stored[key] = name
        return self.stored[key]

    def cin(self, base):
        while True:
            self.cin_counter[base] = self.cin_counter.get(base, 0) + 1
            value = f'{base}{self.cin_counter[base]:06d}'
            if value not in self.used_cins:
                self.used_cins.add(value)
                return value

    def person(self):
        return random.choice(FIRST_NAMES), random.choice(LAST_NAMES)

    def user(self, email, role, prenom, nom, hotel=None, **extra):
        u = User.objects.filter(email=email).first()
        if u:
            return u, False
        u = User(email=email, role=role, prenom=prenom, nom=nom, cin=self.cin('5' if role != 'client' else '7'),
                 telephone=f'+2165{random.randint(1000000, 9999999)}', hotel=hotel, password=self.pwd, **extra)
        u.save()
        return u, True

    # ------------------------------------------------------------------ point d'entrée
    def handle(self, *args, **opts):
        random.seed(2026)
        self.today = timezone.localdate()
        self.now = timezone.now()
        self.pwd = make_password(DEMO_PASSWORD)
        self.photos = Path(settings.BASE_DIR) / 'demo' / 'photos'
        self.stored, self.cin_counter = {}, {}
        self.used_cins = set(User.objects.values_list('cin', flat=True))
        with transaction.atomic():
            if opts['fresh']:
                self.wipe()
            owners = self.owners()
            self.clients = self.make_clients(420)
            created = 0
            for spec in HOTELS:
                if Hotel.objects.filter(name=spec['name']).exists():
                    continue
                self.make_hotel(spec, owners)
                created += 1
            self.complete_existing()
            self.demo_client()
            self.job_seekers()
            self.recruiting()
            self.pending_hotel()
        self.stdout.write(self.style.SUCCESS(
            f'{created} hôtel(s) créé(s). Base : {Hotel.objects.count()} hôtels, {Room.objects.count()} chambres, '
            f'{User.objects.count()} comptes, {Reservation.objects.count()} réservations.'))

    def wipe(self):
        names = [h['name'] for h in HOTELS] + [PENDING_HOTEL['name']]
        hotels = Hotel.objects.filter(name__in=names)
        Invoice.objects.filter(reservation__room__hotel__in=hotels).delete()
        Reservation.objects.filter(room__hotel__in=hotels).delete()
        Booking.objects.filter(hotel__in=hotels).delete()
        staff = User.objects.filter(hotel__in=hotels)
        Payslip.objects.filter(user__in=staff).delete()
        staff.delete()
        hotels.delete()
        guests = User.objects.filter(role='client', email__endswith='@mail.tn')
        Invoice.objects.filter(reservation__client__in=guests).delete()
        Reservation.objects.filter(client__in=guests).delete()
        Booking.objects.filter(client__in=guests).delete()
        guests.delete()
        User.objects.filter(email__endswith='@pro.tn').delete()           # demandeurs d'emploi de démo
        User.objects.filter(email=PENDING_HOTEL['owner'][0]).delete()
        self.used_cins = set(User.objects.values_list('cin', flat=True))

    def owners(self):
        if not User.objects.filter(email='admin@admin.com').exists():
            User.objects.create_superuser('admin@admin.com', DEMO_PASSWORD, cin=self.cin('1'), nom='Administrateur',
                                          prenom='Super', telephone='+21650000001')
        gerant, _ = self.user('gerant@service.com', 'admin', 'Karim', 'Gérant', is_staff=True)
        leila, _ = self.user('leila@service.com', 'admin', 'Leïla', 'Mansour', is_staff=True)
        return {'gerant': gerant, 'leila': leila}

    def make_clients(self, n):
        existing = list(User.objects.filter(role='client', email__endswith='@mail.tn'))
        new = []
        taken = {u.email for u in existing}
        i = 0
        while len(existing) + len(new) < n:
            i += 1
            prenom, nom = self.person()
            email = f'{ascii_slug(prenom)}.{ascii_slug(nom)}{i}@mail.tn'
            if email in taken:
                continue
            taken.add(email)
            new.append(User(email=email, role='client', prenom=prenom, nom=nom, cin=self.cin('7'),
                            telephone=f'+2162{random.randint(1000000, 9999999)}', password=self.pwd))
        User.objects.bulk_create(new)
        return list(User.objects.filter(role='client', email__endswith='@mail.tn'))

    # ------------------------------------------------------------------ un hôtel complet
    def make_hotel(self, spec, owners):
        h = Hotel(owner=owners[spec['owner']], name=spec['name'], phone=spec['phone'], stars=spec['stars'],
                  country=spec['country'], city=spec['city'], address=spec['address'],
                  description=spec['description'], completed_step=3,
                  check_in_from=time(*spec['check_in']), check_out_until=time(*spec['check_out']))
        for cat, (count, price, photo, *_rest) in spec['rooms'].items():
            setattr(h, f'count_{cat}', count)
            setattr(h, f'price_{cat}', Decimal(price))
            setattr(h, f'image_{cat}', self.photo(photo))
        h.save()
        for key in spec['gallery']:
            HotelImage.objects.create(hotel=h, image=self.photo(key))
        rooms = []
        for cat, (count, price, _photo, cap, size, bed, view, feats, desc) in spec['rooms'].items():
            RoomType.objects.create(hotel=h, category=cat, capacity=cap, size_m2=size, bed=bed, view=view,
                                    features=feats, description=desc)
            rooms += [Room(hotel=h, number=f'{PREFIX[cat]}{i:03d}', category=cat, capacity=cap,
                           price_per_night=Decimal(price)) for i in range(1, count + 1)]
        Room.objects.bulk_create(rooms)
        for kind, qty, free, detail in spec['amenities']:
            HotelAmenity.objects.create(hotel=h, kind=kind, quantity=qty, is_free=free, detail=detail)
        for name, board, desc, sup in spec['plans']:
            BookingPlan.objects.create(hotel=h, name=name, board=board, description=desc, supplement=Decimal(sup))
        for name, price, billing in spec['services']:
            HotelService.objects.create(hotel=h, name=name, price=Decimal(price), billing=billing)
        self.make_events(h, spec['events'])
        staff = self.make_staff(h, spec['slug'], spec['staff'])
        self.make_kitchen(h)
        self.make_stays(h, spec['occupancy'], staff.get('cleaner', []))
        self.future_stays(h, spec['occupancy'])
        self.guest_history(h)
        self.stdout.write(f'  {h.name} : {h.rooms.count()} chambres, {sum(len(v) for v in staff.values())} employés')

    def make_events(self, h, events):
        for title, cat, days, (hh, mm), place, cap, price, image, desc in events:
            start = timezone.make_aware(datetime.combine(self.today + timedelta(days=days), time(hh, mm)))
            Event.objects.create(hotel=h, title=title, category=cat, image=self.photo(image), description=desc,
                                 start=start, end=start + timedelta(hours=3), location=place, capacity=cap,
                                 price=Decimal(price))

    # ------------------------------------------------------------------ personnel, contrats, congés, paie
    def make_staff(self, h, slug, counts):
        out = {}
        for role, n in counts.items():
            for i in range(1, n + 1):
                prenom, nom = self.person()
                email = f'{ROLE_SLUG[role]}{"" if role == "rh" else i}.{slug}@service.com'
                u, _ = self.user(email, role, prenom, nom, hotel=h)
                out.setdefault(role, []).append(u)
                self.contract(u, role, i)
        self.hr_life(h, [u for us in out.values() for u in us])
        return out

    def contract(self, u, role, index):
        if hasattr(u, 'contract'):
            return
        positions = POSITIONS[role]
        if index == 1:                       # le premier de chaque métier est le responsable
            title, salary = positions[0]
        elif role == 'cleaner':
            title, salary = positions[1 + index % 2]
        else:
            title, salary = positions[min(index - 1, len(positions) - 1)]
        kind, end = Contract.CDI, None
        if role == 'cleaner' and index == 3:            # saisonnier dont le contrat finit bientôt
            kind, end = Contract.SEASONAL, self.today + timedelta(days=18)
        elif role == 'receptionist' and index == 2:
            kind, end = Contract.CDD, self.today + timedelta(days=150)
        start = self.today - timedelta(days=random.randint(120, 2400))
        Contract.objects.create(user=u, position=title, contract_type=kind, start_date=start, end_date=end,
                                base_salary=Decimal(salary + random.randint(-6, 6) * 10),
                                annual_leave_days=18 if role != 'rh' else 24)
        if u.hotel_id and not Employment.objects.filter(user=u, end__isnull=True).exists():
            Employment.objects.create(user=u, hotel_id=u.hotel_id, role=role, position=title, start=start)

    def hr_life(self, h, people):
        """Congés (un absent aujourd'hui, une demande à valider) et fiches de paie du mois dernier."""
        rh = next((p for p in people if p.role == 'rh'), None)
        ops = [p for p in people if p.role != 'rh']
        if len(ops) >= 3:
            away, asking, past = ops[-1], ops[1], ops[0]
            Leave.objects.create(user=away, kind=Leave.ANNUAL, start=self.today - timedelta(days=2),
                                 end=self.today + timedelta(days=4), status=Leave.APPROVED, decided_by=rh,
                                 decided_at=self.now - timedelta(days=10), reason='Vacances en famille')
            Leave.objects.create(user=asking, kind=Leave.ANNUAL, start=self.today + timedelta(days=9),
                                 end=self.today + timedelta(days=13), reason='Mariage d\'un proche')
            Leave.objects.create(user=past, kind=Leave.SICK, start=self.today - timedelta(days=40),
                                 end=self.today - timedelta(days=38), status=Leave.APPROVED, decided_by=rh,
                                 decided_at=self.now - timedelta(days=40))
        last_month = month_start(month_start(self.today) - timedelta(days=1))
        for p in people:
            c = getattr(p, 'contract', None)
            if c is None or c.start_date > month_end(last_month):
                continue
            bonus = Decimal(random.choice([0, 0, 0, 50, 80, 120]))
            Payslip.objects.create(user=p, hotel=h, month=last_month, base_salary=c.salary_for(last_month),
                                   bonus=bonus, status=Payslip.PAID, method='transfer',
                                   paid_at=timezone.make_aware(datetime.combine(month_end(last_month), time(10))))

    # ------------------------------------------------------------------ cuisine
    def make_kitchen(self, h):
        monday = self.today - timedelta(days=self.today.weekday())
        images = {'Couscous au poisson': 'dish-couscous', 'Couscous à l\'agneau': 'dish-couscous',
                  'Dorade grillée': 'dish-fish'}
        menus = []
        for d in (monday + timedelta(days=i) for i in range(7)):
            if d > self.today + timedelta(days=2):
                continue
            for cat, n in (('entree', 2), ('plat', 2), ('dessert', 1), ('boisson', 1)):
                for name, desc in random.sample(DISHES[cat], n):
                    menus.append(Menu(hotel=h, date=d, name=name, category=cat, description=desc,
                                      image=self.photo(images[name]) if name in images else ''))
        Menu.objects.bulk_create(menus)
        StockProduct.objects.bulk_create([
            StockProduct(hotel=h, name=name, category=cat, unit=unit, threshold=Decimal(thr),
                         quantity=Decimal(max(0, round(qty * random.uniform(.6, 1.4)))))
            for name, cat, unit, qty, thr in STOCK])

    # ------------------------------------------------------------------ séjours et factures
    def make_stays(self, h, occupancy, cleaners):
        """Pour chaque chambre : un séjour en cours (ou une arrivée, un retard, un départ, du ménage…),
        un séjour passé et parfois un séjour à venir. Jamais deux séjours qui se chevauchent."""
        t = self.today
        plans = list(h.plans.all())
        res_specs = []                 # (room, ci, co, status, online)
        room_status = {}
        for room in h.rooms.all():
            r = random.random()
            busy_until = t
            if random.random() < .35:                                    # historique (chiffre d'affaires)
                ci = t - timedelta(days=random.randint(14, 24))      # fini avant tout séjour en cours
                res_specs.append((room, ci, ci + timedelta(days=random.randint(2, 5)), Reservation.CHECKED_OUT,
                                  random.random() < .6))
            if r < occupancy:                                            # client en séjour
                ci, co = t - timedelta(days=random.randint(1, 6)), t + timedelta(days=random.choice([0, 0, 1, 2, 3, 4, 5]))
                res_specs.append((room, ci, co, Reservation.CHECKED_IN, random.random() < .7))
                room_status[room.pk] = Room.OCCUPIED
                busy_until = co
            elif r < occupancy + .08:                                    # arrivée aujourd'hui
                co = t + timedelta(days=random.randint(2, 7))
                res_specs.append((room, t, co, Reservation.CONFIRMED, True))
                busy_until = co
            elif r < occupancy + .095:                                   # arrivée en retard (no-show ?)
                co = t + timedelta(days=3)
                res_specs.append((room, t - timedelta(days=1), co, Reservation.CONFIRMED, True))
                busy_until = co
            elif r < occupancy + .13:                                    # parti ce matin : à nettoyer
                res_specs.append((room, t - timedelta(days=4), t, Reservation.CHECKED_OUT, True))
                room_status[room.pk] = Room.TO_CLEAN
            elif r < occupancy + .14:
                room_status[room.pk] = Room.MAINTENANCE
            if room_status.get(room.pk) != Room.MAINTENANCE and random.random() < .45:   # séjour à venir
                ci = busy_until + timedelta(days=random.randint(1, 8))
                res_specs.append((room, ci, ci + timedelta(days=random.randint(2, 6)),
                                  Reservation.PENDING if random.random() < .25 else Reservation.CONFIRMED, True))

        bookings, reservations = [], []
        for room, ci, co, status, online in res_specs:
            client = random.choice(self.clients)
            plan = random.choice(plans) if plans else None
            nights = (co - ci).days or 1
            amount = (room.price_per_night + (plan.supplement if plan else 0)) * nights
            booking = None
            if online:
                family = room.category == 'family'
                booking = Booking(client=client, hotel=h, full_name=client.full_name,
                                  booking_type='family' if family else 'couple', persons=room.capacity,
                                  children_ages=[6, 9][:max(0, room.capacity - 2)] if family else [],
                                  check_in=ci, check_out=co, plan=plan, total=amount)
                bookings.append(booking)
            reservations.append((Reservation(client=client, room=room, check_in=ci, check_out=co, status=status,
                                             price_override=amount), booking))
        Booking.objects.bulk_create(bookings)
        objs = []
        for res, booking in reservations:
            res.booking = booking
            objs.append(res)
        Reservation.objects.bulk_create(objs)

        invoices = []
        for res in Reservation.objects.filter(room__hotel=h).exclude(status=Reservation.PENDING):
            paid = (res.status == Reservation.CHECKED_OUT or (res.status == Reservation.CHECKED_IN and random.random() < .4)
                    or (res.status == Reservation.CONFIRMED and random.random() < .1))
            when = self.now - timedelta(days=max(0, (t - res.check_out).days)) if res.status == Reservation.CHECKED_OUT \
                else self.now - timedelta(hours=random.randint(1, 72))
            invoices.append(Invoice(reservation=res, amount=res.price_override,
                                    status=Invoice.PAID if paid else Invoice.UNPAID,
                                    method=random.choice(['card', 'cash', 'transfer']) if paid else '',
                                    paid_at=when if paid else None))
        Invoice.objects.bulk_create(invoices)
        for status in (Room.OCCUPIED, Room.TO_CLEAN, Room.MAINTENANCE):
            Room.objects.filter(pk__in=[pk for pk, s in room_status.items() if s == status]).update(status=status)
        tasks = [CleaningTask(room_id=pk, scheduled_for=self.now - timedelta(minutes=random.randint(10, 180)),
                              assigned_to=random.choice(cleaners) if cleaners and random.random() < .6 else None)
                 for pk, s in room_status.items() if s == Room.TO_CLEAN]
        CleaningTask.objects.bulk_create(tasks)

    # part des nuits finalement vendues déjà réservée, selon le nombre de jours avant la nuit
    # (jeu « Hotel booking demand », ml/NOTES.md étape 3 : 91 % à 7 jours, 87 % à 14, 80 % à 30, 67 % à 60)
    BOOKED_SHARE = ((0, .95), (7, .91), (14, .87), (30, .80), (60, .67))

    @classmethod
    def booked_share(cls, lead):
        for (d0, s0), (d1, s1) in zip(cls.BOOKED_SHARE, cls.BOOKED_SHARE[1:]):
            if lead <= d1:
                return s0 + (s1 - s0) * (lead - d0) / (d1 - d0)
        return cls.BOOKED_SHARE[-1][1]

    def future_stays(self, h, occupancy, horizon=60):
        """Réservations des 60 prochaines nuits, comme les verrait un vrai hôtel : on simule le remplissage final de
        chaque chambre (au taux d'occupation de l'hôtel), puis on ne garde que la part déjà réservée aujourd'hui,
        plus faible loin dans le futur. C'est ce que la prévision d'occupation (gestion_hotel/forecast.py) complète.
        Générateur aléatoire à part : les chiffres du jour (arrivées, départs, demandes) ne bougent pas, et la
        fonction peut compléter une base existante (seuls les trous du planning de chaque chambre sont remplis)."""
        rng = random.Random(f'futur-{h.name}')
        t, end = self.today, self.today + timedelta(days=horizon)
        clients = list(User.objects.filter(role='client', email__endswith='@mail.tn')
                       .exclude(email='client@mail.tn').order_by('pk')[:600])
        if not clients:
            return 0
        plans = list(h.plans.all())
        taken = {}
        for room_id, ci, co in (Reservation.objects.active().filter(room__hotel=h, check_out__gt=t)
                                .values_list('room_id', 'check_in', 'check_out')):
            taken.setdefault(room_id, []).append((ci, co))
        mean_gap = 4 * (1 - occupancy) / occupancy          # séjours de 4 nuits en moyenne
        made = []
        for room in h.rooms.exclude(status=Room.MAINTENANCE):
            busy = sorted(taken.get(room.pk, []))
            cursor = t + timedelta(days=1)
            while cursor < end:
                clash = next(((ci, co) for ci, co in busy if ci < cursor + timedelta(days=1) and co > cursor), None)
                if clash:
                    cursor = clash[1]
                    continue
                nights = rng.randint(2, 6)
                co = cursor + timedelta(days=nights)
                free = not any(ci < co and c_o > cursor for ci, c_o in busy)
                if free and rng.random() < self.booked_share((cursor - t).days):
                    made.append((room, cursor, co))
                cursor = co + timedelta(days=round(rng.expovariate(1 / mean_gap)) if mean_gap > 0 else 0)
        bookings, reservations = [], []
        for room, ci, co in made:
            client, plan = rng.choice(clients), (rng.choice(plans) if plans else None)
            amount = (room.price_per_night + (plan.supplement if plan else 0)) * (co - ci).days
            family = room.category == 'family'
            b = Booking(client=client, hotel=h, full_name=client.full_name,
                        booking_type='family' if family else 'couple', persons=room.capacity,
                        children_ages=[6, 9][:max(0, room.capacity - 2)] if family else [],
                        check_in=ci, check_out=co, plan=plan, total=amount)
            bookings.append(b)
            reservations.append(Reservation(client=client, room=room, check_in=ci, check_out=co,
                                            status=Reservation.CONFIRMED, price_override=amount))
        Booking.objects.bulk_create(bookings)
        for r, b in zip(reservations, bookings):
            r.booking = b
        Reservation.objects.bulk_create(reservations)
        Invoice.objects.bulk_create([Invoice(reservation=r, amount=r.price_override, status=Invoice.UNPAID)
                                     for r in Reservation.objects.filter(pk__in=[r.pk for r in reservations])])
        return len(reservations)

    def guest_history(self, h):
        """Un peu d'historique pour les clients qui arrivent cette semaine : environ un sur douze a déjà annulé ou
        n'est pas venu (quelques pour cent, comme dans un vrai hôtel), et certaines réservations ont été faites longtemps à l'avance.
        C'est ce que regarde « Arrivées à risque » (gestion_ia/insights.py). Générateur à part, comme future_stays."""
        rng = random.Random(f'histoire-{h.name}')
        t = self.today
        week = list(Reservation.objects.filter(room__hotel=h, status__in=(Reservation.PENDING, Reservation.CONFIRMED),
                                               check_in__gte=t, check_in__lte=t + timedelta(days=7))
                    .exclude(client__email='client@mail.tn').order_by('pk'))
        rooms = list(h.rooms.all()[:20])
        past = []
        for r in week:
            x = rng.random()
            if x < .015:
                kinds = [Reservation.NO_SHOW] + ([Reservation.CANCELLED] if rng.random() < .5 else [])
            elif x < .04:
                kinds = [Reservation.CANCELLED] * rng.randint(1, 2)
            else:
                kinds = []
            for k in kinds:
                ci = t - timedelta(days=rng.randint(60, 420))
                past.append(Reservation(client_id=r.client_id, room=rng.choice(rooms), check_in=ci,
                                        check_out=ci + timedelta(days=rng.randint(2, 5)), status=k,
                                        price_override=r.price_override))
            if rng.random() < .12:                  # réservée très tôt
                Reservation.objects.filter(pk=r.pk).update(created_at=self.now - timedelta(days=rng.randint(75, 200)))
        Reservation.objects.bulk_create(past)
        return len(past)

    # ------------------------------------------------------------------ un client de démonstration fixe
    def demo_client(self):
        """client@mail.tn : un séjour à venir au Royal et un séjour passé (payé) à Djerba, pour essayer
        l'espace client avec un compte connu de tous."""
        u, created = self.user('client@mail.tn', 'client', 'Amel', 'Ben Salah')
        if not created:
            return
        t = self.today
        for hotel_name, cat, start, nights, status in (('Royal Hammamet Resort', 'family', 6, 4, Reservation.CONFIRMED),
                                                       ('Djerba Lagoon Club', 'couple', -30, 5, Reservation.CHECKED_OUT)):
            h = Hotel.objects.filter(name=hotel_name).first()
            if h is None:
                continue
            ci, co = t + timedelta(days=start), t + timedelta(days=start + nights)
            busy = Reservation.objects.active().filter(room__hotel=h, check_in__lt=co, check_out__gt=ci).values('room')
            room = h.rooms.filter(category=cat).exclude(pk__in=busy).exclude(status=Room.MAINTENANCE).first()
            if room is None:
                continue
            plan = h.plans.first()
            amount = (room.price_per_night + (plan.supplement if plan else 0)) * nights
            b = Booking.objects.create(client=u, hotel=h, full_name=u.full_name,
                                       booking_type='family' if cat == 'family' else 'couple',
                                       persons=room.capacity, children_ages=[7, 10] if cat == 'family' else [],
                                       check_in=ci, check_out=co, plan=plan, total=amount)
            res = Reservation.objects.create(client=u, room=room, booking=b, check_in=ci, check_out=co,
                                             status=status, price_override=amount)
            paid = status == Reservation.CHECKED_OUT
            Invoice.objects.create(reservation=res, amount=amount, status=Invoice.PAID if paid else Invoice.UNPAID,
                                   method='card' if paid else '')

    # ------------------------------------------------------------------ hôtels déjà présents
    def complete_existing(self):
        for name, extra in EXISTING.items():
            h = Hotel.objects.filter(name=name).first()
            if h is None:
                continue
            if not h.amenities.exists():
                for kind, qty, free, detail in extra['amenities']:
                    HotelAmenity.objects.create(hotel=h, kind=kind, quantity=qty, is_free=free, detail=detail)
            if not h.events.filter(start__gte=self.now).exclude(image='').exists():
                self.make_events(h, extra['events'])
            for key, _label, _n, _price, cap in h.room_types():
                RoomType.objects.get_or_create(hotel=h, category=key, defaults={
                    'capacity': cap, 'bed': 'double_bunk' if key == 'family' else 'double',
                    'features': ['aircon', 'wifi', 'tv'], 'size_m2': 40 if key == 'family' else 26})
            staff = list(h.staff.filter(is_active=True))
            if not any(u.role == 'rh' for u in staff):
                prenom, nom = 'Sonia', 'Hammami'
                email = 'rh@service.com' if name == 'Sea Palace' else f'rh.{ascii_slug(name)}@service.com'
                rh, _ = self.user(email, 'rh', prenom, nom, hotel=h)
                staff.append(rh)
            counters = {}
            for u in staff:
                counters[u.role] = counters.get(u.role, 0) + 1
                if u.role in POSITIONS:
                    self.contract(u, u.role, counters[u.role])
            if not Leave.objects.filter(user__in=staff).exists() and not Payslip.objects.filter(user__in=staff).exists():
                self.hr_life(h, staff)


    # ------------------------------------------------------------------ recrutement
    @staticmethod
    def pdf(lines):
        """Petit PDF d'une page (CV ou justificatif de démonstration), sans bibliothèque."""
        def esc(t):
            return t.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        body = 'BT /F1 13 Tf 56 780 Td 19 TL ' + ' '.join(f'({esc(x)}) Tj T*' for x in lines) + ' ET'
        stream = body.encode('cp1252', 'replace')
        objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
                b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R '
                b'/Resources << /Font << /F1 5 0 R >> >> >>',
                b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
                b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>']
        out, offsets = bytearray(b'%PDF-1.4\n'), []
        for i, o in enumerate(objs, 1):
            offsets.append(len(out))
            out += f'{i} 0 obj\n'.encode() + o + b'\nendobj\n'
        xref = len(out)
        out += f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n'.encode()
        out += b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets)
        out += f'trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
        return bytes(out)

    def seeker(self, email, role, prenom, nom, headline, city, years, langs, skills, with_cv):
        from django.core.files.base import ContentFile
        u, created = self.user(email, role, prenom, nom)
        if not created:
            return u
        p = StaffProfile.objects.create(
            user=u, headline=headline, city=city, years_experience=years, languages=langs, skills=skills,
            mobile=random.random() < .4, desired_salary=Decimal(random.choice([900, 1100, 1300, 1600, 2000])),
            available_from=self.today + timedelta(days=random.choice([0, 0, 7, 15, 30])),
            about=f'{headline}. Sérieux, ponctuel, à l\'aise en équipe et avec une clientèle internationale.')
        employers = ['Hôtel El Mouradi', 'Résidence Les Palmiers', 'Dar Zarrouk', 'Hôtel Abou Nawas', 'Club Calimera',
                     'Restaurant Le Golfe', 'Hôtel Majestic', 'Iberostar Selection']
        start = self.today - timedelta(days=365 * max(years, 1))
        for i in range(min(3, max(1, years // 3))):
            end = start + timedelta(days=random.randint(300, 900))
            Experience.objects.create(profile=p, title=random.choice(SEEKER_TITLES[role]), employer=random.choice(employers),
                                      city=random.choice(CITIES), start=start, end=min(end, self.today - timedelta(days=30)),
                                      description='Missions variées en haute saison')
            start = end + timedelta(days=20)
        if with_cv:
            lines = [f'{prenom} {nom}', headline, f'{city} · {u.telephone} · {email}', '',
                     f'Expérience : {years} ans', f'Langues : {langs}', f'Compétences : {skills}', '',
                     'CV de démonstration (données fictives)']
            p.cv.save('cv.pdf', ContentFile(self.pdf(lines)), save=True)
        return u

    def job_seekers(self):
        for email, role, prenom, nom, headline, city, years, langs, skills in SEEKERS:
            self.seeker(email, role, prenom, nom, headline, city, years, langs, skills, with_cv=True)
        roles = ['receptionist'] * 7 + ['chef'] * 6 + ['cleaner'] * 8 + ['rh'] * 3
        for i, role in enumerate(roles, 1):
            prenom, nom = self.person()
            years = random.randint(0, 12)
            title = random.choice(SEEKER_TITLES[role])
            self.seeker(f'{ascii_slug(prenom)}.{ascii_slug(nom)}{i}@pro.tn', role, prenom, nom,
                        f'{title}{", " + str(years) + " ans d" + chr(39) + "expérience" if years else ", premier emploi"}',
                        random.choice(CITIES), years, random.choice(['arabe, français', 'arabe, français, anglais',
                                                                     'arabe, français, italien']),
                        random.choice(['service client, travail en équipe', 'Opera PMS, caisse', 'HACCP, découpe',
                                       'repassage, lingerie', 'paie, recrutement']), with_cv=random.random() < .5)

    def recruiting(self):
        if JobOffer.objects.exists():
            return
        seekers = {r: list(User.objects.filter(email__endswith='@pro.tn', role=r, hotel__isnull=True)
                           .exclude(email__in=[s[0] for s in SEEKERS])) for r in ('receptionist', 'chef', 'cleaner', 'rh')}
        fixed = {s[1]: User.objects.get(email=s[0]) for s in SEEKERS}
        offers = {}
        for hotel_name, who, role, title, ctype, smin, smax, n, days, desc, req in OFFERS:
            h = Hotel.objects.filter(name=hotel_name).first()
            if h is None:
                continue
            author = h.owner if who == 'owner' else User.objects.filter(role='rh', hotel=h).first() or h.owner
            offers[title] = JobOffer.objects.create(
                hotel=h, role=role, title=title, contract_type=ctype, salary_min=smin, salary_max=smax, positions=n,
                start_date=self.today + timedelta(days=days), deadline=self.today + timedelta(days=25),
                description=desc, requirements=req, created_by=author)

        def app(title, user, status, days_ago=3):
            o = offers.get(title)
            if o is None or user is None:
                return
            a = Application.objects.create(offer=o, candidate=user, status=status,
                                           cover_letter='Votre établissement m\'intéresse beaucoup ; je suis disponible rapidement.')
            if status == Application.INTERVIEW:
                a.interview_at = timezone.make_aware(datetime.combine(self.today + timedelta(days=2), time(10, 30)))
                a.save(update_fields=['interview_at'])
            Application.objects.filter(pk=a.pk).update(created_at=self.now - timedelta(days=days_ago))

        pick = lambda r: seekers[r].pop() if seekers[r] else None   # noqa: E731
        app('Réceptionniste de nuit', fixed['receptionist'], Application.INTERVIEW, 6)
        for st in (Application.APPLIED, Application.SHORTLISTED, Application.REJECTED):
            app('Réceptionniste de nuit', pick('receptionist'), st)
        app("Valet ou femme de chambre (saison d'été)", fixed['cleaner'], Application.APPLIED, 1)
        for st in (Application.APPLIED, Application.APPLIED, Application.SHORTLISTED, Application.INTERVIEW):
            app("Valet ou femme de chambre (saison d'été)", pick('cleaner'), st)
        for st in (Application.APPLIED, Application.SHORTLISTED, Application.REJECTED):
            app('Chef de partie (chaud)', pick('chef'), st)
        for st in (Application.APPLIED, Application.APPLIED):
            app('Commis de cuisine', pick('chef'), st)
        app('Responsable des ressources humaines', fixed['rh'], Application.SHORTLISTED, 4)
        app('Responsable des ressources humaines', pick('rh'), Application.APPLIED)
        royal = Hotel.objects.filter(name='Royal Hammamet Resort').first()
        if royal:
            JobProposal.objects.create(
                hotel=royal, candidate=fixed['chef'], role='chef', position='Second de cuisine', contract_type='cdi',
                base_salary=Decimal('1650'), start_date=self.today + timedelta(days=14),
                expires_on=self.today + timedelta(days=7), sent_by=User.objects.filter(role='rh', hotel=royal).first(),
                message='Votre profil nous a beaucoup plu : nous serions heureux de vous accueillir en cuisine.')
            # après l'entretien, la réceptionniste reçoit elle aussi une proposition (liée à sa candidature)
            night = Application.objects.filter(offer__hotel=royal, offer__title='Réceptionniste de nuit',
                                               candidate=fixed['receptionist']).first()
            if night:
                JobProposal.objects.create(
                    hotel=royal, candidate=fixed['receptionist'], role='receptionist', position='Réceptionniste de nuit',
                    contract_type='cdi', base_salary=Decimal('1350'), weekly_hours=48,
                    start_date=self.today + timedelta(days=12), expires_on=self.today + timedelta(days=7),
                    sent_by=User.objects.filter(role='rh', hotel=royal).first(), application=night,
                    message='Votre candidature nous a convaincus : nous serions heureux de vous accueillir à la '
                            'réception de nuit.')
                Application.objects.filter(pk=night.pk).update(status=Application.OFFER)

    def pending_hotel(self):
        from django.core.files.base import ContentFile
        spec = PENDING_HOTEL
        if Hotel.objects.filter(name=spec['name']).exists():
            return
        email, prenom, nom = spec['owner']
        owner, _ = self.user(email, 'admin', prenom, nom)
        h = Hotel(owner=owner, name=spec['name'], phone=spec['phone'], stars=spec['stars'], country=spec['country'],
                  city=spec['city'], address=spec['address'], description=spec['description'], completed_step=3,
                  status=Hotel.PENDING, latitude=Decimal(spec['lat']), longitude=Decimal(spec['lon']),
                  submitted_at=self.now - timedelta(hours=20))
        for cat, (count, price, photo, cap) in spec['rooms'].items():
            setattr(h, f'count_{cat}', count)
            setattr(h, f'price_{cat}', Decimal(price))
            setattr(h, f'image_{cat}', self.photo(photo))
        h.save()
        for key in spec['gallery']:
            HotelImage.objects.create(hotel=h, image=self.photo(key))
        rooms = []
        for cat, (count, price, _photo, cap) in spec['rooms'].items():
            RoomType.objects.create(hotel=h, category=cat, capacity=cap)
            rooms += [Room(hotel=h, number=f'{PREFIX[cat]}{i:03d}', category=cat, capacity=cap,
                           price_per_night=Decimal(price)) for i in range(1, count + 1)]
        Room.objects.bulk_create(rooms)
        BookingPlan.objects.create(hotel=h, name='Petit-déjeuner inclus', board='breakfast', supplement=0)
        HotelAmenity.objects.create(hotel=h, kind='pool')
        HotelAmenity.objects.create(hotel=h, kind='garden')
        for kind, title in (('registre', 'Extrait du registre de commerce'), ('licence', 'Classement touristique ONTT')):
            pdf = self.pdf([title, spec['name'], spec['address'], f'Propriétaire : {prenom} {nom}', '',
                            'Document de démonstration (fictif)'])
            HotelDocument.objects.create(hotel=h, kind=kind, original_name=f'{kind}.pdf',
                                         file=ContentFile(pdf, name=f'{kind}.pdf'))
        from account.models import Notification
        Notification.objects.bulk_create([Notification(user=u, message=f'Nouvel hôtel à vérifier : « {h.name} » ({h.city}).')
                                          for u in User.objects.filter(is_superuser=True)])
