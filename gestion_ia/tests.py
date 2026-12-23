"""Analyse IA : matching candidats ↔ offres, conseils tirés de la prévision, accès aux pages par rôle."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from gestion_hotel.forecast import available
from gestion_hotel.models import Hotel
from gestion_rh.models import Application, JobOffer, Leave, StaffProfile
from gestion_rooms.models import Reservation, Room

from . import insights as I
from .matching import match, rank_candidates, recommended_for

User = get_user_model()
PWD = 'Passw0rd!x'


def user(email, cin, role, hotel=None, **kw):
    return User.objects.create_user(email, PWD, role=role, cin=cin, nom='T', prenom=email.split('@')[0],
                                    telephone='+21650000000', hotel=hotel, **kw)


class Base(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.root = User.objects.create_superuser('root@admin.com', PWD, cin='10000080', nom='R', prenom='R',
                                                  telephone='+21650000000')
        self.owner = user('o@service.com', '10000081', 'admin')
        self.other_owner = user('o2@service.com', '10000082', 'admin')
        self.hotel = Hotel.objects.create(owner=self.owner, name='Hôtel Hammamet', phone='+21672000000', stars=4,
                                          country='Tunisie', city='Hammamet', address='x', completed_step=3,
                                          count_normal=30, price_normal=100)
        self.other = Hotel.objects.create(owner=self.other_owner, name='Autre', phone='+21672000001', stars=3,
                                          country='Tunisie', city='Tozeur', address='x', completed_step=3,
                                          count_normal=5, price_normal=80)
        self.rooms = [Room.objects.create(hotel=self.hotel, number=f'{i:03}', category='normal', capacity=2,
                                          price_per_night=100) for i in range(30)]
        self.rh = user('rh@service.com', '20000081', 'rh', self.hotel)
        self.cleaner = user('c1@service.com', '20000082', 'cleaner', self.hotel)
        self.guest = user('g@mail.tn', '30000081', 'client')
        self.offer = JobOffer.objects.create(
            hotel=self.hotel, role='receptionist', title='Réceptionniste de nuit', created_by=self.rh,
            description='Check-in, check-out, audit de nuit, accueil des clients.',
            requirements='3 ans d\'expérience en réception, anglais et allemand.', salary_min=1200, salary_max=1400,
            start_date=self.today + timedelta(days=20))

    def seeker(self, email, cin, city, years, wish, about='', role='receptionist', mobile=False, avail=None):
        u = user(email, cin, role)
        StaffProfile.objects.create(user=u, city=city, years_experience=years, desired_salary=wish, about=about,
                                    headline=about[:40], skills=about, mobile=mobile, available_from=avail)
        return u


class MatchingTests(Base):
    def test_the_closer_more_experienced_cheaper_candidate_ranks_first(self):
        good = self.seeker('a@pro.tn', '50000081', 'Hammamet', 4, 1300,
                           'Réceptionniste de nuit : check-in, check-out, audit de nuit, anglais, allemand')
        far = self.seeker('b@pro.tn', '50000082', 'Tozeur', 1, 1900, 'Serveur en restaurant')
        ranked = rank_candidates(self.offer, [far, good])
        self.assertEqual([u for u, _ in ranked], [good, far])
        best, worst = ranked[0][1], ranked[1][1]
        self.assertGreaterEqual(best.score, 75)
        self.assertEqual(best.level, 'strong')
        self.assertLess(worst.score, 55)
        self.assertEqual(sum(p['max'] for p in best.parts), 100)
        self.assertTrue(best.shared)                                       # mots communs affichés
        detail = {p['key']: p['detail'] for p in worst.parts}
        self.assertIn('au-dessus', detail['salary'])
        self.assertIn('km', detail['location'])

    def test_moving_and_availability(self):
        mobile = self.seeker('m@pro.tn', '50000083', 'Tozeur', 3, 1300, 'réception', mobile=True)
        late = self.seeker('l@pro.tn', '50000084', 'Hammamet', 3, 1300, 'réception',
                           avail=self.offer.start_date + timedelta(days=30))
        loc = {p['key']: p for p in match(mobile, self.offer).parts}['location']
        self.assertEqual(loc['points'], 0.7 * 15)
        self.assertIn('déménager', loc['detail'])
        av = {p['key']: p for p in match(late, self.offer).parts}['availability']
        self.assertEqual(av['points'], 7.5)

    def test_other_trades_are_not_scored_and_applicants_are_not_recommended(self):
        chef = self.seeker('k@pro.tn', '50000085', 'Hammamet', 5, 1300, 'cuisine', role='chef')
        self.assertFalse(match(chef, self.offer).eligible)
        self.assertEqual(rank_candidates(self.offer, [chef]), [])
        applied = self.seeker('p@pro.tn', '50000086', 'Hammamet', 5, 1300, 'réception')
        fresh = self.seeker('f@pro.tn', '50000087', 'Sousse', 2, 1300, 'réception')
        Application.objects.create(offer=self.offer, candidate=applied)
        self.assertEqual([u for u, _ in recommended_for(self.offer)], [fresh])


class InsightTests(Base):
    def stay(self, room, start, nights, status=Reservation.CONFIRMED, client=None, created_days_ago=2):
        d = self.today + timedelta(days=start)
        r = Reservation.objects.create(client=client or self.guest, room=room, check_in=d,
                                       check_out=d + timedelta(days=nights), status=status)
        Reservation.objects.filter(pk=r.pk).update(created_at=timezone.now() - timedelta(days=created_days_ago))
        return r

    def test_demand_periods_group_consecutive_nights(self):
        d = self.today
        nights = [{'date': d + timedelta(days=i), 'rate': r} for i, r in enumerate([95, 92, 70, 30, 20, 60], 1)]
        periods = I.demand_periods(nights)
        self.assertEqual([(p['kind'], p['nights'], p['rate']) for p in periods], [('high', 2, 94), ('low', 2, 25)])

    def test_cleaners_needed_and_leave_advice(self):
        self.assertEqual(I.cleaners_needed(30), 3)                       # 30 ÷ 15 = 2, repos compris : 3
        fc = {'nights': [{'date': self.today + timedelta(days=i), 'forecast': 30, 'rate': 100, 'extra': 0}
                         for i in range(1, 15)]}
        s = I.staffing(self.hotel, fc)
        self.assertEqual((s['team'], s['peak']['need'], s['peak']['gap']), (1, 3, 2))
        lv = Leave.objects.create(user=self.cleaner, start=self.today + timedelta(days=2),
                                  end=self.today + timedelta(days=3))
        advice = I.leave_advice(self.hotel, [lv], fc)[0]
        self.assertEqual((advice['level'], advice['verdict']), ('bad', 'Déconseillé'))
        far = Leave.objects.create(user=self.cleaner, start=self.today + timedelta(days=90),
                                   end=self.today + timedelta(days=95))
        self.assertEqual(I.leave_advice(self.hotel, [far], fc)[0]['level'], 'unknown')

    def test_risky_arrivals_use_the_client_history(self):
        flaky = user('flaky@mail.tn', '30000082', 'client')
        self.stay(self.rooms[0], -40, 2, Reservation.NO_SHOW, flaky)
        self.stay(self.rooms[0], -20, 2, Reservation.CANCELLED, flaky)
        risky = self.stay(self.rooms[1], 2, 3, Reservation.PENDING, flaky, created_days_ago=90)
        self.stay(self.rooms[2], 2, 3)                                   # client sans histoire : pas listé
        out = I.risky_arrivals([self.hotel], self.today)
        self.assertEqual([x['res'] for x in out], [risky])
        self.assertEqual(out[0]['level'], 'high')
        self.assertEqual(out[0]['score'], 90)              # 10 + absence 40 + annulation 15 + délai 15 + non confirmée 10

    def test_trust_checks_flag_an_incomplete_hotel(self):
        self.other.status = Hotel.PENDING
        self.other.latitude, self.other.longitude = Decimal('48.85'), Decimal('2.35')        # Paris
        self.other.save()
        t = I.trust_checks(self.other)
        failed = {c['label'] for c in t['checks'] if not c['ok']}
        self.assertIn('Position en Tunisie', failed)
        self.assertIn('Photos', failed)
        self.assertEqual(t['level'], 'bad')

    def test_revenue_counts_booked_nights_inside_the_window(self):
        self.stay(self.rooms[0], 1, 3)
        fc = {'nights': [{'date': self.today + timedelta(days=i), 'extra': 0} for i in range(1, 3)]}
        self.assertEqual(I.revenue(self.hotel, fc)['booked'], 200)       # 2 des 3 nuits dans la fenêtre


class AccessTests(Base):
    def get(self, who, name, *args):
        self.client.force_login(who)
        return self.client.get(reverse(name, args=args))

    def test_each_role_lands_on_its_own_page(self):
        self.assertRedirects(self.get(self.root, 'ai_home'), reverse('ai_group'))
        self.assertRedirects(self.get(self.owner, 'ai_home'), reverse('ai_owner'))
        self.assertRedirects(self.get(self.rh, 'ai_home'), reverse('ai_hr'))
        self.assertEqual(self.get(self.cleaner, 'ai_home').status_code, 403)
        self.assertEqual(self.get(self.guest, 'ai_home').status_code, 403)

    def test_pages_and_scopes(self):
        self.assertEqual(self.get(self.owner, 'ai_group').status_code, 403)          # le groupe : super-admin seul
        self.assertEqual(self.get(self.rh, 'ai_owner').status_code, 403)
        self.assertEqual(self.get(self.cleaner, 'ai_hr').status_code, 403)
        self.assertEqual(self.get(self.owner, 'ai_owner_hotel', self.other.pk).status_code, 404)   # pas son hôtel
        self.assertEqual(self.get(self.owner, 'ai_hr_hotel', self.other.pk).status_code, 404)
        r = self.get(self.rh, 'ai_hr')
        self.assertContains(r, 'Réceptionniste de nuit')
        self.assertContains(self.get(self.owner, 'ai_owner'), 'Hôtel Hammamet')
        self.assertContains(self.get(self.root, 'ai_group'), 'Hôtel Hammamet')
        self.assertEqual(self.get(self.rh, 'ai_models').status_code, 200)
        if available():
            self.assertContains(self.get(self.owner, 'ai_owner'), 'Chambres occupées')

    def test_sidebar_shows_the_ai_section(self):
        self.client.force_login(self.root)
        r = self.client.get(reverse('dashboard'))
        self.assertContains(r, reverse('ai_group'))
        self.client.force_login(self.rh)
        self.assertContains(self.client.get(reverse('dashboard')), reverse('ai_hr'))

    def test_scores_appear_in_recruitment_pages(self):
        s = self.seeker('a@pro.tn', '50000088', 'Hammamet', 4, 1300, 'réception, check-in, anglais')
        Application.objects.create(offer=self.offer, candidate=s)
        r = self.get(self.rh, 'recruit_offer', self.offer.pk)
        self.assertContains(r, 'class="match ')
        self.client.force_login(self.rh)
        r = self.client.get(reverse('recruit_talent') + f'?offre={self.offer.pk}')
        self.assertEqual(r.status_code, 200)
        fresh = self.seeker('f@pro.tn', '50000089', 'Nabeul', 2, 1250, 'réception')
        self.client.force_login(fresh)
        self.assertContains(self.client.get(reverse('job_detail', args=[self.offer.pk])), 'Votre compatibilité')
        self.assertContains(self.client.get(reverse('dashboard')), 'class="match ')
