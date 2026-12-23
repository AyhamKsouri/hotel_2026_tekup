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
from gestion_rh.models import Contract, Leave, Payslip, month_end, month_start
from gestion_rooms.models import Booking, CleaningTask, Invoice, Reservation, Room

from .demo_data import DISHES, EXISTING, FIRST_NAMES, HOTELS, LAST_NAMES, POSITIONS, STOCK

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
        self.stdout.write(self.style.SUCCESS(
            f'{created} hôtel(s) créé(s). Base : {Hotel.objects.count()} hôtels, {Room.objects.count()} chambres, '
            f'{User.objects.count()} comptes, {Reservation.objects.count()} réservations.'))

    def wipe(self):
        names = [h['name'] for h in HOTELS]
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
