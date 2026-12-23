"""Inscription des professionnels, recrutement (offres, candidatures, propositions), vérification des hôtels."""
import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from account.models import Notification
from gestion_hotel.models import Hotel, HotelDocument

from . import recruitment as R
from .models import Application, Contract, Employment, JobOffer, JobProposal, Payslip, StaffProfile

User = get_user_model()
PWD = 'Passw0rd!x'
TMP = tempfile.mkdtemp()
PDF = b'%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n'


def make_user(email, cin, role, hotel=None, **extra):
    return User.objects.create_user(email, PWD, role=role, cin=cin, nom='Test', prenom=email.split('@')[0],
                                    telephone='+21650000000', hotel=hotel, **extra)


def make_hotel(owner, name, status=Hotel.APPROVED):
    return Hotel.objects.create(owner=owner, name=name, phone='+21671000000', stars=4, country='Tunisie',
                                city='Tunis', address='x', completed_step=3, count_normal=1, price_normal=100,
                                status=status)


@override_settings(MEDIA_ROOT=TMP, PRIVATE_MEDIA_ROOT=TMP)
class RecruitBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        self.root = User.objects.create_superuser('root@admin.com', PWD, cin='10000090', nom='R', prenom='R',
                                                  telephone='+21650000000')
        self.owner = make_user('owner@service.com', '10000091', 'admin')
        self.hotel = make_hotel(self.owner, 'Hôtel A')
        self.rh = make_user('rh@service.com', '20000091', 'rh', self.hotel)
        self.seeker = make_user('chef@pro.tn', '50000091', 'chef')
        self.rh_seeker = make_user('hichem@pro.tn', '50000092', 'rh')
        self.client_user = make_user('guest@mail.tn', '30000091', 'client')

    def as_(self, user):
        self.client.force_login(user)
        return self.client

    def offer(self, role='chef', hotel=None, **kw):
        return JobOffer.objects.create(hotel=hotel or self.hotel, role=role, title=kw.pop('title', 'Chef de partie'),
                                       description='Poste', created_by=self.rh, **kw)


class SignupTests(RecruitBase):
    def test_professional_signs_up_without_hotel_and_sees_only_job_search(self):
        r = self.client.post(reverse('signup_pro'), {
            'profession': 'receptionist', 'prenom': 'Ines', 'nom': 'K', 'cin': '50000099', 'telephone': '+21650111222',
            'email': 'ines@pro.tn', 'city': 'Sousse', 'password1': 'Un-Mot2Passe!', 'password2': 'Un-Mot2Passe!'})
        self.assertRedirects(r, reverse('my_profile'))
        u = User.objects.get(email='ines@pro.tn')
        self.assertEqual((u.role, u.hotel_id, u.is_staff), ('receptionist', None, False))
        self.assertEqual(u.staff_profile.city, 'Sousse')
        # aucun espace de travail tant qu'aucun hôtel ne l'a embauchée
        self.assertEqual(self.client.get(reverse('reception_today')).status_code, 403)
        self.assertEqual(self.client.get(reverse('reservation_list')).status_code, 403)
        self.assertTemplateUsed(self.client.get(reverse('dashboard')), 'dashboards/seeker.html')
        self.assertEqual(self.client.get(reverse('job_board')).status_code, 200)

    def test_owner_signs_up_and_his_hotel_waits_for_validation(self):
        r = self.client.post(reverse('signup_owner'), {
            'prenom': 'Sami', 'nom': 'B', 'cin': '10000099', 'telephone': '+21650111223', 'email': 'sami@hotel.tn',
            'password1': 'Un-Mot2Passe!', 'password2': 'Un-Mot2Passe!'})
        self.assertRedirects(r, reverse('hotel_new'))
        owner = User.objects.get(email='sami@hotel.tn')
        self.assertEqual((owner.role, owner.is_staff, owner.is_superuser), ('admin', False, False))
        self.client.post(reverse('hotel_new'), {'name': 'Les Jasmins', 'phone': '+21672000000', 'stars': 3,
                                                'country': 'Tunisie', 'city': 'Nabeul', 'address': 'Av. X',
                                                'description': 'Un petit hôtel'})
        self.assertEqual(Hotel.objects.get(name='Les Jasmins').status, Hotel.DRAFT)


class HotelVerificationTests(RecruitBase):
    def setUp(self):
        super().setUp()
        self.new_owner = make_user('new@hotel.tn', '10000092', 'admin')
        self.pending = make_hotel(self.new_owner, 'Les Jasmins', Hotel.DRAFT)
        self.pending.description = 'Un hôtel familial à Nabeul, à cinq minutes de la plage et du marché de la poterie.'
        self.pending.save()

    def test_unverified_hotel_is_invisible_and_cannot_be_booked(self):
        self.assertNotContains(self.client.get(reverse('client_hotels')), 'Les Jasmins')
        self.assertEqual(self.client.get(reverse('client_hotel_detail', args=[self.pending.pk])).status_code, 404)
        self.assertEqual(self.as_(self.client_user).get(reverse('client_hotel_book', args=[self.pending.pk])).status_code,
                         404)
        # le propriétaire voit l'aperçu
        r = self.as_(self.new_owner).get(reverse('client_hotel_detail', args=[self.pending.pk]))
        self.assertContains(r, 'Aperçu')

    def test_submission_needs_the_full_file_then_superadmin_decides(self):
        c = self.as_(self.new_owner)
        c.post(reverse('hotel_submit', args=[self.pending.pk]))
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Hotel.DRAFT)                     # il manque photos, position, pièces
        from gestion_hotel.models import HotelImage
        for i in range(3):
            HotelImage.objects.create(hotel=self.pending, image=SimpleUploadedFile(f'p{i}.jpg', b'x'))
        c.post(reverse('hotel_verify', args=[self.pending.pk]), {'action': 'location', 'latitude': '36.45',
                                                                 'longitude': '10.73'})
        c.post(reverse('hotel_verify', args=[self.pending.pk]), {
            'action': 'document', 'kind': 'registre', 'file': SimpleUploadedFile('registre.pdf', PDF, 'application/pdf')})
        doc = HotelDocument.objects.get(hotel=self.pending)
        c.post(reverse('hotel_submit', args=[self.pending.pk]))
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Hotel.PENDING)
        self.assertTrue(Notification.objects.filter(user=self.root, message__contains='Les Jasmins').exists())
        # pièce justificative : propriétaire et super-administrateur seulement
        self.assertEqual(c.get(reverse('hotel_doc', args=[doc.pk])).status_code, 200)
        self.assertEqual(self.as_(self.owner).get(reverse('hotel_doc', args=[doc.pk])).status_code, 404)
        self.assertEqual(self.as_(self.owner).get(reverse('review_queue')).status_code, 403)
        # refus impossible sans message, puis demande de modifications, puis validation
        root = self.as_(self.root)
        root.post(reverse('review_decide', args=[self.pending.pk]), {'decision': 'reject', 'note': ''})
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Hotel.PENDING)
        root.post(reverse('review_decide', args=[self.pending.pk]), {'decision': 'changes', 'note': 'Photo de façade ?'})
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Hotel.CHANGES)
        self.assertTrue(Notification.objects.filter(user=self.new_owner, message__contains='Photo de façade').exists())
        root.post(reverse('review_decide', args=[self.pending.pk]), {'decision': 'approve'})
        self.pending.refresh_from_db()
        self.assertEqual((self.pending.status, self.pending.reviewed_by), (Hotel.APPROVED, self.root))
        self.assertContains(self.client.get(reverse('client_hotels')), 'Les Jasmins')

    def test_documents_are_not_in_public_media(self):
        d = HotelDocument.objects.create(hotel=self.pending, kind='cin', original_name='cin.pdf',
                                         file=SimpleUploadedFile('cin.pdf', PDF))
        self.assertIsNone(d.file.url)                      # pas d'adresse publique
        self.assertTrue(d.file.name.startswith('hotel_docs/'))


class RecruitmentFlowTests(RecruitBase):
    def test_rh_posts_seeker_applies_rh_proposes_seeker_accepts(self):
        offer = self.offer(positions=1)
        self.assertContains(self.as_(self.seeker).get(reverse('job_board')), 'Chef de partie')
        self.client.post(reverse('job_detail', args=[offer.pk]), {'cover_letter': 'Disponible'})
        app = Application.objects.get(offer=offer, candidate=self.seeker)
        self.assertTrue(Notification.objects.filter(user=self.rh, message__contains='candidature').exists())
        c = self.as_(self.rh)
        c.post(reverse('recruit_application_move', args=[app.pk]), {'status': 'shortlisted'})
        app.refresh_from_db()
        self.assertEqual(app.status, Application.SHORTLISTED)
        start = timezone.localdate() + timedelta(days=10)
        r = c.post(f"{reverse('recruit_proposal_new', args=[self.seeker.pk])}?candidature={app.pk}", {
            'hotel': self.hotel.pk, 'position': 'Chef de partie', 'contract_type': 'cdi', 'base_salary': '1600',
            'weekly_hours': '48', 'start_date': start, 'expires_on': timezone.localdate() + timedelta(days=5)})
        self.assertRedirects(r, reverse('recruit_proposals'))
        p = JobProposal.objects.get(candidate=self.seeker)
        app.refresh_from_db()
        self.assertEqual(app.status, Application.OFFER)
        self.as_(self.seeker).post(reverse('proposal_answer', args=[p.pk, 'accept']))
        self.seeker.refresh_from_db()
        self.assertEqual((self.seeker.hotel, self.seeker.role), (self.hotel, 'chef'))
        self.assertEqual(self.seeker.contract.base_salary, Decimal('1600'))
        self.assertTrue(Employment.objects.filter(user=self.seeker, hotel=self.hotel, end__isnull=True).exists())
        offer.refresh_from_db()
        app.refresh_from_db()
        self.assertEqual((offer.status, app.status), (JobOffer.FILLED, Application.HIRED))
        # désormais employé : il travaille dans la cuisine de l'hôtel
        self.assertEqual(self.client.get(reverse('menu_week')).status_code, 200)

    def test_who_recruits_whom(self):
        self.assertEqual(R.recruitable_roles(self.owner), ('rh',))                      # le propriétaire : le RH
        self.assertEqual(set(R.recruitable_roles(self.rh)), {'receptionist', 'chef', 'cleaner'})
        c = self.as_(self.rh)
        r = c.post(reverse('recruit_offer_new'), {'hotel': self.hotel.pk, 'role': 'rh', 'title': 'RH', 'description': 'x',
                                                  'contract_type': 'cdi', 'positions': 1, 'status': 'open'})
        self.assertEqual(r.status_code, 200)                                          # un RH ne recrute pas de RH
        self.assertFalse(JobOffer.objects.filter(role='rh').exists())
        self.assertNotContains(c.get(reverse('recruit_talent')), self.rh_seeker.full_name)
        self.assertContains(self.as_(self.owner).get(reverse('recruit_talent')), self.rh_seeker.full_name)
        self.assertNotContains(self.client.get(reverse('recruit_talent')), self.seeker.full_name)

    def test_unverified_hotel_cannot_recruit_and_offer_is_hidden(self):
        other = make_user('owner2@service.com', '10000093', 'admin')
        draft = make_hotel(other, 'Pas encore validé', Hotel.PENDING)
        offer = self.offer(role='rh', hotel=draft, title='RH recherché')
        self.assertNotIn(offer, JobOffer.objects.visible())
        self.assertNotContains(self.client.get(reverse('job_board')), 'RH recherché')
        self.assertEqual(list(R.recruiter_hotels(other)), [])
        ok, _ = R.can_apply(self.rh_seeker, offer)
        self.assertFalse(ok)

    def test_application_rules(self):
        offer = self.offer()
        self.assertFalse(R.can_apply(self.rh_seeker, offer)[0])           # autre métier
        self.assertFalse(R.can_apply(self.rh, offer)[0])                  # déjà employé
        self.assertFalse(R.can_apply(self.client_user, offer)[0])         # pas un professionnel
        R.apply(self.seeker, offer)
        self.assertFalse(R.can_apply(self.seeker, offer)[0])              # une seule fois
        app = Application.objects.get()
        R.withdraw(app)
        self.assertTrue(R.can_apply(self.seeker, offer)[0])               # après retrait, il peut repostuler

    def test_expired_proposal_cannot_be_accepted(self):
        p = JobProposal.objects.create(hotel=self.hotel, candidate=self.seeker, role='chef', position='Commis',
                                       base_salary=900, start_date=timezone.localdate(),
                                       expires_on=timezone.localdate() - timedelta(days=1), sent_by=self.rh)
        self.as_(self.seeker).post(reverse('proposal_answer', args=[p.pk, 'accept']))
        self.seeker.refresh_from_db()
        p.refresh_from_db()
        self.assertIsNone(self.seeker.hotel_id)
        self.assertEqual(p.status, JobProposal.EXPIRED)

    def test_unverified_owner_and_jobless_rh_see_no_candidates(self):
        other = make_user('owner3@service.com', '10000094', 'admin')
        make_hotel(other, 'En attente', Hotel.PENDING)
        self.assertRedirects(self.as_(other).get(reverse('recruit_talent')), reverse('hotel_list'))
        self.assertEqual(self.as_(self.rh_seeker).get(reverse('recruit_talent')).status_code, 302)

    def test_cv_is_private(self):
        StaffProfile.objects.create(user=self.seeker, cv=SimpleUploadedFile('cv.pdf', PDF))
        self.assertEqual(self.as_(self.seeker).get(reverse('cv_download', args=[self.seeker.pk])).status_code, 200)
        self.assertEqual(self.as_(self.rh).get(reverse('cv_download', args=[self.seeker.pk])).status_code, 200)
        self.assertEqual(self.as_(self.rh_seeker).get(reverse('cv_download', args=[self.seeker.pk])).status_code, 404)
        self.assertEqual(self.as_(self.client_user).get(reverse('cv_download', args=[self.seeker.pk])).status_code, 404)

    def test_end_of_contract_sends_employee_back_to_job_search(self):
        recep = make_user('recep@service.com', '20000094', 'receptionist', self.hotel)
        Contract.objects.create(user=recep, position='Réceptionniste', base_salary=1200)
        Employment.objects.create(user=recep, hotel=self.hotel, role='receptionist', position='Réceptionniste',
                                  start=timezone.localdate() - timedelta(days=200))
        Payslip.objects.create(user=recep, hotel=self.hotel, month=timezone.localdate(), base_salary=1200,
                               status=Payslip.PAID, method='cash')
        self.as_(self.rh).post(reverse('rh_employee_release', args=[recep.pk]), {'reason': 'Fin de CDD'})
        recep.refresh_from_db()
        self.assertIsNone(recep.hotel_id)
        self.assertTrue(recep.is_active)
        self.assertEqual(Employment.objects.get(user=recep).end_reason, 'Fin de CDD')
        slip = Payslip.objects.get(user=recep)
        self.assertEqual(self.client.get(reverse('rh_payslip_print', args=[slip.pk])).status_code, 200)  # paie gardée
        self.assertTrue(R.job_seekers().filter(pk=recep.pk).exists())


class OneHrPerHotelTests(RecruitBase):
    """Règle du groupe : un seul responsable RH en poste par hôtel, partout où un RH peut arriver."""

    def test_the_database_refuses_a_second_active_hr(self):
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_user('rh2@service.com', '20000095', 'rh', self.hotel)
        old = make_user('rh.old@service.com', '20000096', 'rh', self.hotel, is_active=False)   # ancien RH : permis
        self.assertFalse(old.is_active)
        make_user('rh.other@service.com', '20000097', 'rh', make_hotel(self.owner, 'Hôtel B'))  # autre hôtel : permis

    def test_owner_cannot_add_a_second_hr_by_hand(self):
        r = self.as_(self.owner).post(reverse('rh_employee_add'), {
            'acc-prenom': 'Deux', 'acc-nom': 'RH', 'acc-cin': '20000098', 'acc-telephone': '+21650000001',
            'acc-email': 'rh2@service.com', 'acc-role': 'rh', 'acc-hotel': self.hotel.pk, 'acc-password': 'Un-Mot2Passe!',
            'ctr-position': 'RH', 'ctr-contract_type': 'cdi', 'ctr-start_date': timezone.localdate(),
            'ctr-base_salary': '2000', 'ctr-weekly_hours': 40, 'ctr-annual_leave_days': 18})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Un seul RH par hôtel')
        self.assertFalse(User.objects.filter(email='rh2@service.com').exists())

    def test_superadmin_form_and_reactivation_follow_the_rule(self):
        from account.forms import UserAdminForm
        data = {'cin': '20000099', 'nom': 'X', 'prenom': 'Y', 'telephone': '+21650000002', 'email': 'rh3@service.com',
                'role': 'rh', 'hotel': self.hotel.pk, 'is_active': True, 'password': 'Un-Mot2Passe!'}
        form = UserAdminForm(data, admin=self.root)
        self.assertFalse(form.is_valid())
        self.assertIn('role', form.errors)
        self.assertTrue(UserAdminForm({**data, 'is_active': False}, admin=self.root).is_valid())   # inactif : permis
        old = make_user('rh.old@service.com', '20000100', 'rh', self.hotel, is_active=False)
        self.as_(self.owner).post(reverse('rh_employee_toggle', args=[old.pk]))
        old.refresh_from_db()
        self.assertFalse(old.is_active)                                  # réactivation refusée

    def test_no_hr_ad_once_the_post_is_filled(self):
        c = self.as_(self.root)
        r = c.post(reverse('recruit_offer_new'), {'hotel': self.hotel.pk, 'role': 'rh', 'title': 'RH',
                                                  'description': 'x', 'contract_type': 'cdi', 'positions': 1,
                                                  'status': 'open'})
        self.assertContains(r, 'Un seul RH par hôtel')
        other = make_hotel(self.owner, 'Hôtel C')
        r = c.post(reverse('recruit_offer_new'), {'hotel': other.pk, 'role': 'rh', 'title': 'RH', 'description': 'x',
                                                  'contract_type': 'cdi', 'positions': 2, 'status': 'open'})
        self.assertContains(r, 'une annonce de RH n&#x27;a qu&#x27;un poste')
        stale = self.offer(role='rh', title='RH ancien')                 # annonce restée ouverte
        self.assertNotIn(stale, JobOffer.objects.visible())
        self.assertFalse(R.can_apply(self.rh_seeker, stale)[0])

    def test_hiring_an_hr_closes_the_post_for_everyone_else(self):
        hotel = make_hotel(self.owner, 'Sans RH')
        offer = JobOffer.objects.create(hotel=hotel, role='rh', title='Responsable RH', description='x',
                                        created_by=self.owner)
        other = make_user('rh.b@pro.tn', '50000093', 'rh')
        app = R.apply(other, offer)
        start = timezone.localdate() + timedelta(days=10)
        mk = lambda who: JobProposal.objects.create(                     # noqa: E731
            hotel=hotel, candidate=who, role='rh', position='RH', base_salary=2000, start_date=start,
            expires_on=timezone.localdate() + timedelta(days=5), sent_by=self.owner)
        first, second = mk(self.rh_seeker), mk(make_user('rh.c@pro.tn', '50000094', 'rh'))
        R.accept(first)
        second.refresh_from_db()
        app.refresh_from_db()
        offer.refresh_from_db()
        self.assertEqual((second.status, app.status, offer.status),
                         (JobProposal.CANCELLED, Application.REJECTED, JobOffer.FILLED))
        self.assertTrue(Notification.objects.filter(user=other, message__contains='a été pourvu').exists())
        with self.assertRaises(ValidationError):
            R.send_proposal(JobProposal(hotel=hotel, candidate=other, role='rh', position='RH', base_salary=2000,
                                        start_date=start, expires_on=start, sent_by=self.owner))
