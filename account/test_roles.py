"""Hiérarchie des rôles et périmètre de chacun (refonte du 23/12/2026).

super-administrateur : tout le groupe · administrateur : SES hôtels · personnel : SON hôtel · client : ses séjours."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from account.models import Notification
from gestion_hotel.models import Event, Hotel
from gestion_rooms import services
from gestion_rooms.models import CleaningTask, Invoice, Reservation, Room

User = get_user_model()
PWD = 'Passw0rd!x'


class RoleScopeTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        n = iter(range(10000001, 10000100))
        mk = lambda email, role, hotel=None, **kw: User.objects.create_user(
            email, PWD, role=role, cin=str(next(n)), nom='N', prenom=email.split('@')[0], telephone='+21650000000',
            hotel=hotel, **kw)
        self.admin_a = mk('dir.a@grand.tn', 'admin')
        self.admin_b = mk('dir.b@grand.tn', 'admin')
        self.hotel_a = self._hotel(self.admin_a, 'Sea Palace', 'A')
        self.hotel_b = self._hotel(self.admin_b, 'Mountain Lodge', 'B')
        self.clean_a = mk('clean.a@grand.tn', 'cleaner', self.hotel_a)
        self.clean_b = mk('clean.b@grand.tn', 'cleaner', self.hotel_b)
        self.recep_b = mk('recep.b@grand.tn', 'receptionist', self.hotel_b)
        self.guest = mk('ali@gmail.com', 'client')

    def _hotel(self, owner, name, p):
        h = Hotel.objects.create(owner=owner, name=name, phone='+21671123456', stars=4, country='Tunisie',
                                 city='Tunis', address='x', completed_step=3, count_normal=2,
                                 price_normal=Decimal('100'))
        for i in (1, 2):
            Room.objects.create(hotel=h, number=f'{p}00{i}', category='normal', capacity=2, price_per_night=100)
        return h

    def stay(self, number, start, status=Reservation.CONFIRMED, paid=False):
        r = Reservation.objects.create(client=self.guest, room=Room.objects.get(number=number), status=status,
                                       check_in=self.today + timedelta(days=start),
                                       check_out=self.today + timedelta(days=start + 2))
        Invoice.objects.create(reservation=r, amount=r.total, status='paid' if paid else 'unpaid',
                               method='cash' if paid else '')
        return r

    # ---------------------------------------------------------------- ménage
    def test_cleaners_only_see_and_hear_about_their_hotel(self):
        stay_a = self.stay('A001', -2, status=Reservation.CHECKED_IN)
        services.check_out(stay_a)
        self.assertTrue(Notification.objects.filter(user=self.clean_a, message__contains='A001').exists())
        self.assertFalse(Notification.objects.filter(user=self.clean_b).exists())
        CleaningTask.objects.create(room=Room.objects.get(number='B001'))
        self.client.force_login(self.clean_a)
        r = self.client.get(reverse('cleaner_todo'))
        self.assertContains(r, 'A001')
        self.assertNotContains(r, 'B001')
        task_b = CleaningTask.objects.get(room__number='B001')
        self.assertEqual(self.client.post(reverse('cleaner_mark_done', args=[task_b.pk])).status_code, 404)

    # ---------------------------------------------------------------- administrateurs
    def test_admin_only_reaches_his_own_hotels(self):
        res_b = self.stay('B001', 3)
        event_b = Event.objects.create(hotel=self.hotel_b, title='Soirée B', location='Salle',
                                       start=timezone.now() + timedelta(days=5))
        self.client.force_login(self.admin_a)
        self.assertNotContains(self.client.get(reverse('reservation_list')), 'B001')
        self.assertEqual(self.client.post(reverse('reservation_cancel', args=[res_b.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('event_list')), 'Soirée B')
        self.assertEqual(self.client.get(reverse('event_edit', args=[event_b.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('user_list')), 'recep.b@grand.tn')
        self.assertEqual(self.client.get(reverse('user_edit', args=[self.recep_b.pk])).status_code, 404)
        # un événement se crée forcément dans un de SES hôtels
        r = self.client.post(reverse('event_add'), {'hotel': self.hotel_b.pk, 'title': 'Intrus', 'location': 'x',
                                                   'start': '2030-01-01T20:00', 'capacity': 10, 'price': 0})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Event.objects.filter(title='Intrus').exists())

    def test_admin_dashboard_summarises_each_of_his_hotels(self):
        self.stay('A001', -1, status=Reservation.CHECKED_IN, paid=True)
        Invoice.objects.filter(status='paid').update(paid_at=timezone.now())
        self.client.force_login(self.admin_a)
        r = self.client.get(reverse('dashboard'))
        rows = r.context['hotel_rows']
        self.assertEqual([x['hotel'] for x in rows], [self.hotel_a])
        self.assertEqual((rows[0]['in_house'], rows[0]['occupancy'], rows[0]['revenue']), (1, 50, Decimal('200')))

    # ---------------------------------------------------------------- clients
    def test_client_can_cancel_only_before_arrival_and_before_paying(self):
        self.client.force_login(self.guest)
        future = self.stay('A001', 5)
        started = self.stay('A002', 0)
        paid = self.stay('B001', 10, paid=True)
        for res, allowed in ((started, False), (paid, False), (future, True)):
            self.client.post(reverse('client_cancel', args=[res.pk]))
            res.refresh_from_db()
            self.assertEqual(res.status == Reservation.CANCELLED, allowed, res.room.number)

    def test_everyone_can_edit_their_profile_but_not_their_email(self):
        self.client.force_login(self.guest)
        r = self.client.post(reverse('profile'), {'action': 'info', 'prenom': 'Ali', 'nom': 'Ben Salah',
                                                  'telephone': '+21698111222', 'email': 'pirate@x.tn'})
        self.assertRedirects(r, reverse('profile'))
        self.guest.refresh_from_db()
        self.assertEqual((self.guest.nom, self.guest.email), ('Ben Salah', 'ali@gmail.com'))
        r = self.client.post(reverse('profile'), {'action': 'password', 'old_password': PWD,
                                                  'new_password1': 'Nouveau-Mdp-42', 'new_password2': 'Nouveau-Mdp-42'})
        self.assertRedirects(r, reverse('profile'))
        self.guest.refresh_from_db()
        self.assertTrue(self.guest.check_password('Nouveau-Mdp-42'))
