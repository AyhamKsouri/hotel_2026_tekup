"""Fiche d'un hôtel après sa création (chambres, prix, équipements, formules), pages publiques,
client absent (no-show), listes paginées et outils du chef."""
import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from gestion_repas.models import Menu, StockProduct
from gestion_rooms.models import Invoice, Reservation, Room

from .models import BookingPlan, Event, Hotel, HotelAmenity

User = get_user_model()
PWD = 'Passw0rd!x'
MEDIA = tempfile.mkdtemp()


def make_user(email, cin, role, hotel=None, **extra):
    return User.objects.create_user(email, PWD, role=role, cin=cin, nom='Test', prenom='T', telephone='+21650000000',
                                    hotel=hotel, **extra)


@override_settings(MEDIA_ROOT=MEDIA)
class ManageBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.owner = make_user('owner@service.com', '10000020', 'admin', is_staff=True)
        self.hotel = Hotel.objects.create(owner=self.owner, name='Sea Palace', phone='+21671000000', stars=4,
                                          country='Tunisie', city='Hammamet', address='x', completed_step=3,
                                          count_normal=2, price_normal=Decimal('100'), image_normal='hotels/n.jpg')
        for n in ('N001', 'N002'):
            Room.objects.create(hotel=self.hotel, number=n, category='normal', capacity=2, price_per_night=100)
        self.guest = make_user('guest@mail.tn', '30000020', 'client')
        self.client.force_login(self.owner)

    def rooms_post(self, **over):
        data = {'category': 'normal', 'normal-price': '150', 'normal-count': '4', 'normal-capacity': '3',
                'normal-bed': 'double', 'normal-size_m2': '28', 'normal-view': 'sea',
                'normal-features': ['wifi', 'balcony'], 'normal-description': 'Vue mer.'}
        data.update(over)
        return self.client.post(reverse('hotel_rooms', args=[self.hotel.pk]), data)


class HotelSettingsTests(ManageBase):
    def test_price_and_room_count_can_change_after_creation(self):
        booked = Reservation.objects.create(client=self.guest, room=Room.objects.get(number='N001'),
                                            check_in=timezone.localdate() + timedelta(days=3),
                                            check_out=timezone.localdate() + timedelta(days=5))
        self.assertEqual(self.rooms_post().status_code, 302)
        self.hotel.refresh_from_db()
        self.assertEqual(self.hotel.price_normal, Decimal('150'))
        self.assertEqual(self.hotel.rooms.count(), 4)
        self.assertEqual(set(self.hotel.rooms.values_list('price_per_night', flat=True)), {Decimal('150')})
        self.assertEqual(set(self.hotel.rooms.values_list('capacity', flat=True)), {3})
        booked.refresh_from_db()
        self.assertEqual(booked.total, Decimal('200'))           # le séjour déjà réservé garde son prix
        info = self.hotel.type_details.get(category='normal')
        self.assertEqual((info.view, info.features, info.capacity), ('sea', ['wifi', 'balcony'], 3))
        self.assertEqual(self.hotel.room_types()[0][4], 3)          # la réservation en ligne suit la capacité

    def test_rooms_that_were_booked_are_never_removed(self):
        Reservation.objects.create(client=self.guest, room=Room.objects.get(number='N002'),
                                   check_in=timezone.localdate(), check_out=timezone.localdate() + timedelta(days=1))
        r = self.rooms_post(**{'normal-count': '0', 'normal-price': '100'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'jamais été réservées')
        self.assertEqual(self.hotel.rooms.count(), 2)

    def test_amenities_are_saved_and_shown_and_filterable(self):
        self.client.post(reverse('hotel_amenities', args=[self.hotel.pk]),
                         {'amenities': '1', 'has_pool': 'on', 'qty_pool': '2', 'free_pool': 'on',
                          'detail_pool': 'chauffée', 'has_spa': 'on', 'qty_spa': '1'})
        self.assertEqual(HotelAmenity.objects.get(hotel=self.hotel, kind='pool').quantity, 2)
        self.assertFalse(HotelAmenity.objects.get(hotel=self.hotel, kind='spa').is_free)
        self.client.logout()
        r = self.client.get(reverse('client_hotel_detail', args=[self.hotel.pk]))
        self.assertContains(r, '2 piscines')
        self.assertContains(r, 'payant sur place')
        self.assertContains(self.client.get(reverse('client_hotels'), {'a': 'pool'}), 'Sea Palace')
        self.assertNotContains(self.client.get(reverse('client_hotels'), {'a': 'beach'}), 'Sea Palace')

    def test_plan_meals_are_guessed_from_the_name(self):
        self.client.post(reverse('hotel_plans', args=[self.hotel.pk]), {
            'plans-TOTAL_FORMS': '1', 'plans-INITIAL_FORMS': '0', 'plans-MIN_NUM_FORMS': '1',
            'plans-MAX_NUM_FORMS': '1000', 'plans-0-name': 'Demi-pension', 'plans-0-board': 'room_only',
            'plans-0-description': '', 'plans-0-supplement': '40'})
        self.assertEqual(BookingPlan.objects.get(hotel=self.hotel).board, 'half_board')

    def test_another_admin_cannot_open_the_settings(self):
        self.client.force_login(make_user('other@service.com', '10000021', 'admin', is_staff=True))
        for name in ('hotel_detail', 'hotel_info', 'hotel_rooms', 'hotel_plans', 'hotel_amenities'):
            self.assertEqual(self.client.get(reverse(name, args=[self.hotel.pk])).status_code, 404, name)

    def test_room_type_page_is_public(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('client_room_type', args=[self.hotel.pk, 'normal'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('client_room_type', args=[self.hotel.pk, 'vip'])).status_code, 404)


class FrontDeskTests(ManageBase):
    def setUp(self):
        super().setUp()
        self.recep = make_user('recep@service.com', '20000020', 'receptionist', self.hotel)

    def test_guest_who_never_came_frees_the_room(self):
        today = timezone.localdate()
        res = Reservation.objects.create(client=self.guest, room=Room.objects.get(number='N001'), status='confirmed',
                                         check_in=today - timedelta(days=1), check_out=today + timedelta(days=2))
        Invoice.objects.create(reservation=res, amount=300)
        self.client.force_login(self.recep)
        r = self.client.get(reverse('reception_today'), {'tab': 'late'})
        self.assertEqual([x.pk for x in r.context['page'].object_list], [res.pk])
        self.client.post(reverse('reservation_noshow', args=[res.pk]))
        res.refresh_from_db()
        self.assertEqual(res.status, Reservation.NO_SHOW)
        self.assertFalse(Invoice.objects.filter(reservation=res).exists())
        self.assertTrue(res.room.is_free_between(today, today + timedelta(days=2)))

    def test_long_reservation_lists_are_paginated_and_searchable(self):
        day = timezone.localdate() + timedelta(days=10)
        room = Room.objects.get(number='N001')
        for i in range(30):
            Reservation.objects.create(client=self.guest, room=room, status='checked_out',
                                       check_in=day + timedelta(days=2 * i), check_out=day + timedelta(days=2 * i + 1))
        Reservation.objects.create(client=self.recep, room=Room.objects.get(number='N002'), check_in=day,
                                   check_out=day + timedelta(days=1))
        self.client.force_login(self.recep)
        r = self.client.get(reverse('reservation_list'))
        self.assertEqual(len(r.context['rows']), 25)
        self.assertEqual(r.context['page'].paginator.count, 31)
        r = self.client.get(reverse('reservation_list'), {'q': 'N002'})
        self.assertEqual(r.context['page'].paginator.count, 1)

    def test_room_board_shows_every_room_with_its_state(self):
        Room.objects.filter(number='N002').update(status='maintenance')
        self.client.force_login(self.recep)
        r = self.client.get(reverse('room_availability'))
        states = {k: n for k, _l, _c, n in r.context['states']}
        self.assertEqual((states['available'], states['maintenance']), (1, 1))
        self.assertContains(r, reverse('room_detail', args=[Room.objects.get(number='N001').pk]))


class KitchenAndEventsTests(ManageBase):
    def setUp(self):
        super().setUp()
        self.chef = make_user('chef@service.com', '20000021', 'chef', self.hotel)
        self.client.force_login(self.chef)

    def test_stock_buttons_and_shopping_list(self):
        p = StockProduct.objects.create(hotel=self.hotel, name='Tomates', category='legumes', quantity=3, threshold=5)
        self.client.post(reverse('stock_adjust', args=[p.pk]), {'delta': '-5'})
        p.refresh_from_db()
        self.assertEqual(p.quantity, 0)                               # jamais négatif
        self.client.post(reverse('stock_adjust', args=[p.pk]), {'delta': '99999999'})
        p.refresh_from_db()
        self.assertEqual(p.quantity, 0)                               # valeur absurde refusée
        self.assertContains(self.client.get(reverse('shopping_list')), 'Acheter 10')

    def test_copy_yesterday_menu_without_duplicates(self):
        today = timezone.localdate()
        Menu.objects.create(hotel=self.hotel, date=today - timedelta(days=1), name='Lablabi', category='entree')
        for _ in range(2):
            self.client.post(reverse('menu_copy_day'), {'to': today.isoformat()})
        self.assertEqual(Menu.objects.filter(hotel=self.hotel, date=today, name='Lablabi').count(), 1)
        self.assertContains(self.client.get(reverse('menu_week')), 'Lablabi')

    def test_events_page_is_public_and_highlights_the_next_event(self):
        Event.objects.create(hotel=self.hotel, title='Nuit du malouf', category='concert', location='Patio',
                             start=timezone.now() + timedelta(days=2))
        self.client.logout()
        r = self.client.get(reverse('client_events'))
        self.assertEqual(r.context['featured'].title, 'Nuit du malouf')
        self.assertContains(r, 'Entrée libre')


@override_settings(MEDIA_ROOT=MEDIA)
class SeedDemoTests(TestCase):
    def test_seed_demo_from_an_empty_database(self):
        """La commande que lance un coéquipier après avoir cloné le dépôt : tout se crée, sans chevauchement,
        et la relancer ne duplique rien."""
        from io import StringIO

        from django.core.management import call_command
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(Hotel.objects.public().count(), 7)
        self.assertEqual(Hotel.objects.get(name='Hôtel Les Jasmins').status, Hotel.PENDING)    # à vérifier
        self.assertEqual(Hotel.objects.get(name='Royal Hammamet Resort').rooms.count(), 300)
        for email in ('admin@admin.com', 'gerant@service.com', 'leila@service.com', 'rh.royal@service.com',
                      'reception1.royal@service.com', 'chef1.royal@service.com', 'menage1.royal@service.com',
                      'client@mail.tn', 'chef.libre@pro.tn', 'proprio@service.com'):
            self.assertTrue(User.objects.get(email=email).check_password(PWD), email)
        for room in Room.objects.filter(hotel__name='Royal Hammamet Resort'):
            stays = list(room.reservations.active().order_by('check_in'))
            self.assertTrue(all(b.check_in >= a.check_out for a, b in zip(stays, stays[1:])), room.number)
        n = Reservation.objects.count()
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual((Hotel.objects.count(), Reservation.objects.count()), (8, n))
