"""Ressources humaines : périmètre du RH, contrats, paie (CNSS 9,18 %), congés, départs."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from account.models import Notification
from gestion_hotel.models import Hotel
from gestion_rooms import services
from gestion_rooms.models import Room

from .models import Contract, Leave, Payslip, month_start

User = get_user_model()
PWD = 'Passw0rd!x'


def make_user(email, cin, role, hotel=None, **extra):
    return User.objects.create_user(email, PWD, role=role, cin=cin, nom='Test', prenom=email.split('@')[0],
                                    telephone='+21650000000', hotel=hotel, **extra)


def make_hotel(owner, name):
    return Hotel.objects.create(owner=owner, name=name, phone='+21671000000', stars=4, country='Tunisie',
                                city='Tunis', address='x', completed_step=3, count_normal=1, price_normal=100)


class HrBase(TestCase):
    def setUp(self):
        self.owner = make_user('owner@service.com', '10000010', 'admin', is_staff=True)
        self.other = make_user('other@service.com', '10000011', 'admin', is_staff=True)
        self.hotel = make_hotel(self.owner, 'Hôtel A')
        self.hotel_b = make_hotel(self.other, 'Hôtel B')
        self.rh = make_user('rh@service.com', '20000010', 'rh', self.hotel)
        self.recep = make_user('recep@service.com', '20000011', 'receptionist', self.hotel)
        self.cleaner = make_user('clean@service.com', '20000012', 'cleaner', self.hotel)
        self.recep_b = make_user('recepb@service.com', '20000013', 'receptionist', self.hotel_b)

    def as_(self, user):
        self.client.force_login(user)
        return self.client

    def account(self, **over):
        data = {'acc-prenom': 'Nadia', 'acc-nom': 'Ben Ali', 'acc-cin': '20000099', 'acc-telephone': '+21650111222',
                'acc-email': 'nadia@service.com', 'acc-role': 'receptionist', 'acc-hotel': self.hotel.pk,
                'acc-password': 'Un-Mot2Passe!', 'ctr-position': 'Réceptionniste', 'ctr-contract_type': 'cdi',
                'ctr-start_date': '2026-01-05', 'ctr-base_salary': '1200', 'ctr-weekly_hours': '48',
                'ctr-annual_leave_days': '18'}
        data.update(over)
        return data


class ScopeTests(HrBase):
    def test_rh_sees_only_the_operations_staff_of_his_hotel(self):
        r = self.as_(self.rh).get(reverse('rh_team'))
        self.assertContains(r, self.recep.full_name)
        self.assertNotContains(r, self.recep_b.full_name)          # autre hôtel
        self.assertNotContains(r, self.owner.full_name)            # le propriétaire n'est pas son employé
        self.assertEqual(self.client.get(reverse('rh_employee', args=[self.recep_b.pk])).status_code, 404)

    def test_rh_creates_an_employee_with_his_contract(self):
        r = self.as_(self.rh).post(reverse('rh_employee_add'), self.account())
        u = User.objects.get(email='nadia@service.com')
        self.assertRedirects(r, reverse('rh_employee', args=[u.pk]))
        self.assertEqual((u.role, u.hotel, u.is_staff, u.is_superuser), ('receptionist', self.hotel, False, False))
        self.assertEqual(u.contract.base_salary, Decimal('1200'))
        self.assertTrue(u.check_password('Un-Mot2Passe!'))

    def test_rh_cannot_create_an_admin_another_rh_or_staff_for_another_hotel(self):
        c = self.as_(self.rh)
        for over in ({'acc-role': 'admin'}, {'acc-role': 'rh'}, {'acc-hotel': self.hotel_b.pk}):
            r = c.post(reverse('rh_employee_add'), self.account(**over))
            self.assertEqual(r.status_code, 200, over)
        self.assertFalse(User.objects.filter(email='nadia@service.com').exists())

    def test_owner_appoints_the_rh_and_another_owner_cannot_touch_his_staff(self):
        # un seul RH par hôtel : refusé tant que le RH actuel est en poste
        r = self.as_(self.owner).post(reverse('rh_employee_add'), self.account(**{'acc-role': 'rh'}))
        self.assertContains(r, 'Un seul RH par hôtel')
        self.rh.is_active = False
        self.rh.save()
        r = self.client.post(reverse('rh_employee_add'), self.account(**{'acc-role': 'rh'}))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(User.objects.get(email='nadia@service.com').role, 'rh')
        self.assertEqual(self.as_(self.other).get(reverse('rh_employee', args=[self.recep.pk])).status_code, 404)

    def test_operations_staff_cannot_open_hr_pages(self):
        for name in ('rh_team', 'rh_payroll', 'rh_leaves'):
            self.assertEqual(self.as_(self.recep).get(reverse(name)).status_code, 403, name)
        self.assertEqual(self.as_(self.recep).get(reverse('rh_my_space')).status_code, 200)


class PayrollTests(HrBase):
    def test_payslips_are_prepared_from_the_contract_with_cnss(self):
        Contract.objects.create(user=self.recep, position='Réceptionniste', base_salary=Decimal('1000'),
                                start_date=date(2025, 1, 1))
        month = month_start(timezone.localdate())
        self.as_(self.rh).post(reverse('rh_payroll_generate'), {'month': f'{month:%Y-%m}'})
        slip = Payslip.objects.get(user=self.recep)
        self.assertEqual((slip.base_salary, slip.cnss, slip.net), (Decimal('1000.00'), Decimal('91.80'), Decimal('908.20')))
        self.client.post(reverse('rh_payroll_generate'), {'month': f'{month:%Y-%m}'})      # pas de doublon
        self.assertEqual(Payslip.objects.count(), 1)
        r = self.client.post(reverse('rh_payslip_edit', args=[slip.pk]),
                             {'base_salary': '1000', 'bonus': '100', 'overtime': '0', 'deductions': '0', 'note': ''})
        slip.refresh_from_db()
        self.assertEqual(slip.net, Decimal('999.02'))                                    # 1100 − 9,18 %
        self.client.post(reverse('rh_payslip_pay', args=[slip.pk]), {'method': 'transfer'})
        slip.refresh_from_db()
        self.assertEqual(slip.status, Payslip.PAID)
        self.assertTrue(Notification.objects.filter(user=self.recep, message__contains='999.02').exists())
        self.assertEqual(r.status_code, 302)

    def test_salary_is_prorated_when_hired_during_the_month(self):
        c = Contract(user=self.recep, position='x', base_salary=Decimal('3100'), start_date=date(2026, 3, 17))
        self.assertEqual(c.salary_for(date(2026, 3, 1)), Decimal('1500.00'))                  # 15 jours sur 31

    def test_employee_only_sees_his_own_payslip(self):
        mine = Payslip.objects.create(user=self.recep, hotel=self.hotel, month=date(2026, 1, 1), base_salary=900,
                                      status=Payslip.PAID, method='cash')
        self.assertEqual(self.as_(self.recep).get(reverse('rh_payslip_print', args=[mine.pk])).status_code, 200)
        self.assertEqual(self.as_(self.cleaner).get(reverse('rh_payslip_print', args=[mine.pk])).status_code, 404)

    def test_leaving_employee_is_deactivated_and_keeps_his_payslips(self):
        Payslip.objects.create(user=self.recep, hotel=self.hotel, month=date(2026, 1, 1), base_salary=900)
        self.as_(self.rh).post(reverse('rh_employee_toggle', args=[self.recep.pk]))
        self.recep.refresh_from_db()
        self.assertFalse(self.recep.is_active)
        # même l'admin ne peut pas « supprimer » un compte qui a un historique : il est désactivé
        self.as_(self.owner).post(reverse('user_delete', args=[self.recep.pk]))
        self.assertTrue(User.objects.filter(pk=self.recep.pk).exists())
        self.assertEqual(Payslip.objects.filter(user=self.recep).count(), 1)


class LeaveTests(HrBase):
    def test_staff_asks_rh_decides_employee_is_told(self):
        start = timezone.localdate() + timedelta(days=10)
        self.as_(self.cleaner).post(reverse('rh_my_space'), {'kind': 'annual', 'start': start,
                                                              'end': start + timedelta(days=2), 'reason': ''})
        lv = Leave.objects.get(user=self.cleaner)
        self.assertEqual(lv.status, Leave.PENDING)
        self.assertTrue(Notification.objects.filter(user=self.rh, message__contains='congé').exists())
        self.as_(self.rh).post(reverse('rh_leave_decide', args=[lv.pk, 'approve']))
        lv.refresh_from_db()
        self.assertEqual(lv.status, Leave.APPROVED)
        self.assertTrue(Notification.objects.filter(user=self.cleaner, message__contains='acceptée').exists())

    def test_overlapping_requests_are_refused(self):
        start = timezone.localdate() + timedelta(days=5)
        Leave.objects.create(user=self.cleaner, start=start, end=start + timedelta(days=3))
        self.as_(self.cleaner).post(reverse('rh_my_space'), {'kind': 'annual', 'start': start + timedelta(days=1),
                                                              'end': start + timedelta(days=6)})
        self.assertEqual(Leave.objects.filter(user=self.cleaner).count(), 1)

    def test_rh_leave_request_goes_to_the_owner(self):
        start = timezone.localdate() + timedelta(days=5)
        self.as_(self.rh).post(reverse('rh_my_space'), {'kind': 'annual', 'start': start, 'end': start})
        self.assertTrue(Notification.objects.filter(user=self.owner, message__contains='congé').exists())
        self.assertFalse(Notification.objects.filter(user=self.rh, message__contains='Demande').exists())

    def test_cleaner_on_leave_gets_no_cleaning_job(self):
        on_leave = make_user('clean2@service.com', '20000014', 'cleaner', self.hotel)
        today = timezone.localdate()
        Leave.objects.create(user=on_leave, start=today, end=today, status=Leave.APPROVED)
        room = Room.objects.create(hotel=self.hotel, number='N001', category='normal', price_per_night=100)
        self.assertEqual(list(services._cleaners(room)), [self.cleaner])
