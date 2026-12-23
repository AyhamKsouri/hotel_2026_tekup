"""Prévision d'occupation : comptage des nuits réservées et sortie du modèle ML."""
from datetime import timedelta
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from gestion_rooms.models import Reservation, Room

from . import forecast as F
from .models import Hotel

User = get_user_model()


class ForecastTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('o@service.com', 'Passw0rd!x', role='admin', cin='10000070', nom='O',
                                              prenom='O', telephone='+21650000000')
        self.guest = User.objects.create_user('g@mail.tn', 'Passw0rd!x', role='client', cin='30000070', nom='G',
                                              prenom='G', telephone='+21650000000')
        self.hotel = Hotel.objects.create(owner=self.owner, name='H', phone='+21671000000', stars=3, country='T',
                                          city='T', address='x', completed_step=3, count_normal=4, price_normal=100)
        self.rooms = [Room.objects.create(hotel=self.hotel, number=f'N{i}', category='normal', capacity=2,
                                          price_per_night=100) for i in range(4)]
        self.today = timezone.localdate()

    def stay(self, room, start, nights, status=Reservation.CONFIRMED):
        d = self.today + timedelta(days=start)
        return Reservation.objects.create(client=self.guest, room=room, check_in=d, check_out=d + timedelta(days=nights),
                                          status=status)

    def test_booked_rooms_are_counted_per_night(self):
        self.stay(self.rooms[0], 1, 3)                                   # nuits 1, 2, 3
        self.stay(self.rooms[1], 2, 1)                                   # nuit 2 (départ le jour 3 : nuit 3 libre)
        self.stay(self.rooms[2], 1, 5, status=Reservation.CANCELLED)     # annulée : ne compte pas
        nights = [self.today + timedelta(days=i) for i in range(1, 5)]
        self.assertEqual(F.booked_per_night(self.hotel, nights), [1, 2, 1, 0])

    @skipUnless(F.available(), 'modèle ML ou bibliothèques absents (requirements-ml.txt)')
    def test_forecast_is_a_rate_never_below_what_is_booked(self):
        for r in self.rooms:
            self.stay(r, 3, 2)                                           # complet les nuits 3 et 4
        fc = F.forecast(self.hotel, days=30, today=self.today)
        self.assertEqual(len(fc['nights']), 30)
        for n in fc['nights']:
            self.assertTrue(0 <= n['booked'] <= n['forecast'] <= 4)
            self.assertEqual(n['forecast'], n['booked'] + n['extra'])
        self.assertEqual(fc['nights'][2]['forecast'], 4)
        self.assertTrue(0 <= fc['week_rate'] <= 100)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse('hotel_detail', args=[self.hotel.pk])), 'Occupation prévue')

    def test_no_rooms_means_no_forecast(self):
        Room.objects.all().delete()
        self.assertIsNone(F.forecast(self.hotel))
