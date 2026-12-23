"""Ressources humaines d'un hôtel : contrat de chaque employé, fiches de paie mensuelles, congés.

Le RH d'un hôtel gère le personnel d'exploitation (réception, cuisine, ménage) de SON hôtel ;
l'administrateur (propriétaire) voit et peut tout faire pour les hôtels qu'il dirige, y compris
pour le RH lui-même. Les fiches de paie sont conservées même si l'employé quitte l'hôtel
(son compte est désactivé, pas supprimé).
"""
import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from account.storage import private_storage

# cotisation sociale (CNSS) à la charge du salarié, en Tunisie : 9,18 % du salaire brut
CNSS_EMPLOYEE_RATE = Decimal('0.0918')
CENTS = Decimal('0.01')


def money(v):
    return Decimal(v).quantize(CENTS, rounding=ROUND_HALF_UP)


def month_start(d):
    return d.replace(day=1)


def month_end(d):
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


class Contract(models.Model):
    CDI, CDD, SEASONAL, INTERN = 'cdi', 'cdd', 'saison', 'stage'
    TYPE_CHOICES = [(CDI, 'CDI'), (CDD, 'CDD'), (SEASONAL, 'Saisonnier'), (INTERN, 'Stage')]
    LIMITED = (CDD, SEASONAL, INTERN)          # contrats avec une date de fin

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='contract',
                                verbose_name='employé')
    position = models.CharField('poste', max_length=100, help_text='Ex. « Réceptionniste de nuit ».')
    contract_type = models.CharField('type de contrat', max_length=8, choices=TYPE_CHOICES, default=CDI)
    start_date = models.DateField('date d\'embauche', default=timezone.localdate)
    end_date = models.DateField('fin du contrat', null=True, blank=True,
                                help_text='Obligatoire pour un CDD, un contrat saisonnier ou un stage.')
    base_salary = models.DecimalField('salaire brut mensuel (TND)', max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(0)])
    weekly_hours = models.PositiveSmallIntegerField('heures par semaine', default=48,
                                                    validators=[MinValueValidator(1), MaxValueValidator(60)])
    annual_leave_days = models.PositiveSmallIntegerField('jours de congé par an', default=18,
                                                         validators=[MaxValueValidator(60)])

    class Meta:
        verbose_name = 'contrat'

    def __str__(self):
        return f'{self.user} – {self.position}'

    def clean(self):
        if self.contract_type in self.LIMITED and not self.end_date:
            raise ValidationError({'end_date': 'Indiquez la date de fin de ce contrat.'})
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'La fin du contrat doit être après l\'embauche.'})

    @property
    def ends_soon(self):
        """Contrat à durée limitée qui se termine dans les 30 jours (à renouveler ou non)."""
        if not self.end_date:
            return False
        return 0 <= (self.end_date - timezone.localdate()).days <= 30

    def salary_for(self, month):
        """Salaire de base d'un mois, au prorata si l'employé est arrivé ou part pendant ce mois."""
        first, last = month_start(month), month_end(month)
        start = max(first, self.start_date)
        end = min(last, self.end_date) if self.end_date else last
        if end < start:
            return Decimal(0)
        worked, total = (end - start).days + 1, (last - first).days + 1
        return money(self.base_salary * worked / total)

    def leave_used(self, year=None):
        year = year or timezone.localdate().year
        days = 0
        for lv in self.user.leaves.filter(kind=Leave.ANNUAL, status=Leave.APPROVED,
                                          start__year=year):
            days += lv.days
        return days

    def leave_left(self, year=None):
        return self.annual_leave_days - self.leave_used(year)


class Payslip(models.Model):
    DRAFT, PAID = 'draft', 'paid'
    STATUS_CHOICES = [(DRAFT, 'À payer'), (PAID, 'Payée')]
    METHOD_CHOICES = [('transfer', 'Virement'), ('cash', 'Espèces'), ('cheque', 'Chèque')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='payslips',
                             verbose_name='employé')
    # l'hôtel au moment de la paie (l'employé peut changer d'hôtel ensuite)
    hotel = models.ForeignKey('gestion_hotel.Hotel', on_delete=models.PROTECT, related_name='payslips')
    month = models.DateField('mois')
    base_salary = models.DecimalField('salaire de base', max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(0)])
    bonus = models.DecimalField('primes', max_digits=10, decimal_places=2, default=0,
                                validators=[MinValueValidator(0)])
    overtime = models.DecimalField('heures supplémentaires', max_digits=10, decimal_places=2, default=0,
                                   validators=[MinValueValidator(0)])
    deductions = models.DecimalField('autres retenues', max_digits=10, decimal_places=2, default=0,
                                     validators=[MinValueValidator(0)],
                                     help_text='Absences non payées, avance sur salaire…')
    note = models.CharField('remarque', max_length=200, blank=True)
    status = models.CharField('statut', max_length=6, choices=STATUS_CHOICES, default=DRAFT)
    method = models.CharField('mode de paiement', max_length=8, choices=METHOD_CHOICES, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-month', 'user__nom']
        verbose_name = 'fiche de paie'
        constraints = [models.UniqueConstraint(fields=['user', 'month'], name='uniq_payslip_per_month')]

    def __str__(self):
        return f'Fiche de paie {self.user} – {self.month:%m/%Y}'

    @property
    def gross(self):
        return money(self.base_salary + self.bonus + self.overtime)

    @property
    def cnss(self):
        return money(self.gross * CNSS_EMPLOYEE_RATE)

    @property
    def net(self):
        return money(self.gross - self.cnss - self.deductions)

    def clean(self):
        if self.base_salary is not None and self.deductions is not None:
            gross = (self.base_salary or 0) + (self.bonus or 0) + (self.overtime or 0)
            if self.deductions > gross - gross * CNSS_EMPLOYEE_RATE:
                raise ValidationError({'deductions': 'Les retenues dépassent le salaire du mois.'})

    def save(self, *args, **kwargs):
        self.month = month_start(self.month)
        if self.status == self.PAID and not self.paid_at:
            self.paid_at = timezone.now()
        if self.status == self.DRAFT:
            self.paid_at = None
        super().save(*args, **kwargs)


class LeaveQuerySet(models.QuerySet):
    def on(self, day):
        """Congés approuvés qui couvrent ce jour."""
        return self.filter(status=Leave.APPROVED, start__lte=day, end__gte=day)


class Leave(models.Model):
    ANNUAL, SICK, UNPAID, OTHER = 'annual', 'sick', 'unpaid', 'other'
    KIND_CHOICES = [(ANNUAL, 'Congé annuel'), (SICK, 'Maladie'), (UNPAID, 'Congé sans solde'),
                    (OTHER, 'Autre absence')]
    PENDING, APPROVED, REFUSED, CANCELLED = 'pending', 'approved', 'refused', 'cancelled'
    STATUS_CHOICES = [(PENDING, 'À valider'), (APPROVED, 'Accepté'), (REFUSED, 'Refusé'),
                      (CANCELLED, 'Annulé')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='leaves',
                             verbose_name='employé')
    kind = models.CharField('type', max_length=8, choices=KIND_CHOICES, default=ANNUAL)
    start = models.DateField('du')
    end = models.DateField('au (inclus)')
    reason = models.CharField('motif', max_length=200, blank=True)
    status = models.CharField('statut', max_length=10, choices=STATUS_CHOICES, default=PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='+')
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = LeaveQuerySet.as_manager()

    class Meta:
        ordering = ['-start']
        verbose_name = 'congé'

    def __str__(self):
        return f'{self.get_kind_display()} {self.user} ({self.start:%d/%m} → {self.end:%d/%m})'

    @property
    def days(self):
        return (self.end - self.start).days + 1 if self.start and self.end else 0

    def clean(self):
        if self.start and self.end:
            if self.end < self.start:
                raise ValidationError({'end': 'La fin doit être le même jour ou après le début.'})
            if self.days > 90:
                raise ValidationError({'end': 'Une absence ne peut pas dépasser 90 jours d\'un coup.'})
            if self.user_id:
                clash = Leave.objects.filter(user_id=self.user_id, status__in=[self.PENDING, self.APPROVED],
                                             start__lte=self.end, end__gte=self.start).exclude(pk=self.pk)
                if clash.exists():
                    raise ValidationError('Cet employé a déjà une absence demandée ou acceptée sur ces dates.')


# ======================================================================
# RECRUTEMENT : les professionnels s'inscrivent eux-mêmes, les hôtels recrutent
#   propriétaire (admin) -> recrute le RH de ses hôtels
#   RH -> recrute réception, cuisine, ménage pour SON hôtel
#   un professionnel sans hôtel ne voit que les offres d'emploi, ses candidatures et ses propositions
# ======================================================================
def cv_path(instance, filename):
    import uuid
    return f'cv/{instance.user_id}/{uuid.uuid4().hex}.pdf'


def photo_path(instance, filename):
    import uuid
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'jpg'
    return f'profiles/{instance.user_id}/{uuid.uuid4().hex}.{ext}'


class StaffProfile(models.Model):
    """Profil professionnel (le « CV ») d'un employé d'hôtel, avec ou sans emploi."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='staff_profile')
    headline = models.CharField('titre du profil', max_length=120, blank=True,
                                help_text='Ex. « Chef de partie, 6 ans en hôtel 5 étoiles ».')
    photo = models.ImageField('photo', upload_to=photo_path, blank=True)
    city = models.CharField('ville', max_length=80, blank=True)
    mobile = models.BooleanField('prêt à déménager', default=False)
    available_from = models.DateField('disponible à partir du', null=True, blank=True)
    years_experience = models.PositiveSmallIntegerField('années d\'expérience', default=0,
                                                        validators=[MaxValueValidator(60)])
    desired_salary = models.DecimalField('salaire souhaité (brut, TND)', max_digits=10, decimal_places=2,
                                         null=True, blank=True, validators=[MinValueValidator(0)])
    languages = models.CharField('langues', max_length=200, blank=True, help_text='Ex. arabe, français, anglais')
    skills = models.CharField('compétences', max_length=300, blank=True,
                              help_text='Séparées par des virgules : Opera PMS, accueil VIP, pâtisserie…')
    about = models.TextField('présentation', blank=True)
    cv = models.FileField('CV (PDF)', upload_to=cv_path, blank=True, storage=private_storage)
    open_to_work = models.BooleanField('visible des recruteurs', default=True,
                                       help_text='Décochez pour ne plus apparaître dans la liste des candidats.')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'profil professionnel'

    def __str__(self):
        return f'Profil de {self.user}'

    def skill_list(self):
        return [x.strip() for x in self.skills.split(',') if x.strip()]

    def completeness(self):
        """Pourcentage de remplissage (un profil complet est mieux classé chez les recruteurs)."""
        checks = [self.headline, self.city, self.about, self.skills, self.languages, self.cv,
                  self.available_from, self.years_experience, self.experiences.exists()]
        return round(100 * sum(1 for c in checks if c) / len(checks))


class Experience(models.Model):
    profile = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='experiences')
    title = models.CharField('poste', max_length=100)
    employer = models.CharField('établissement', max_length=120)
    city = models.CharField('ville', max_length=80, blank=True)
    start = models.DateField('début')
    end = models.DateField('fin', null=True, blank=True, help_text='Vide si c\'est votre poste actuel.')
    description = models.CharField('missions', max_length=300, blank=True)

    class Meta:
        ordering = ['-start']

    def __str__(self):
        return f'{self.title} – {self.employer}'


class JobOfferQuerySet(models.QuerySet):
    def visible(self):
        """Offres ouvertes d'hôtels validés, dont la date limite n'est pas passée."""
        today = timezone.localdate()
        from django.contrib.auth import get_user_model
        staffed = get_user_model().objects.filter(role='rh', is_active=True, hotel__isnull=False).values('hotel')
        return (self.filter(status=JobOffer.OPEN, hotel__status='approved', hotel__completed_step__gte=3)
                .filter(models.Q(deadline__isnull=True) | models.Q(deadline__gte=today))
                .exclude(role='rh', hotel__in=staffed))           # un seul RH par hôtel


class JobOffer(models.Model):
    DRAFT, OPEN, CLOSED, FILLED = 'draft', 'open', 'closed', 'filled'
    STATUS_CHOICES = [(DRAFT, 'Brouillon'), (OPEN, 'Publiée'), (CLOSED, 'Fermée'), (FILLED, 'Pourvue')]

    hotel = models.ForeignKey('gestion_hotel.Hotel', on_delete=models.CASCADE, related_name='job_offers')
    role = models.CharField('métier', max_length=20)
    title = models.CharField('intitulé du poste', max_length=120)
    contract_type = models.CharField('contrat', max_length=8, choices=Contract.TYPE_CHOICES, default=Contract.CDI)
    salary_min = models.DecimalField('salaire de (TND brut / mois)', max_digits=10, decimal_places=2, null=True,
                                     blank=True, validators=[MinValueValidator(0)])
    salary_max = models.DecimalField('à', max_digits=10, decimal_places=2, null=True, blank=True,
                                     validators=[MinValueValidator(0)])
    positions = models.PositiveSmallIntegerField('postes à pourvoir', default=1,
                                                 validators=[MinValueValidator(1), MaxValueValidator(50)])
    start_date = models.DateField('prise de poste', null=True, blank=True)
    deadline = models.DateField('candidatures jusqu\'au', null=True, blank=True)
    description = models.TextField('le poste')
    requirements = models.TextField('profil recherché', blank=True)
    status = models.CharField('statut', max_length=8, choices=STATUS_CHOICES, default=OPEN)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = JobOfferQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'offre d\'emploi'

    def __str__(self):
        return f'{self.title} – {self.hotel.name}'

    def clean(self):
        if self.salary_min and self.salary_max and self.salary_max < self.salary_min:
            raise ValidationError({'salary_max': 'Le maximum doit être supérieur au minimum.'})

    @property
    def role_label(self):
        from account.models import ROLE_CHOICES
        return dict(ROLE_CHOICES).get(self.role, self.role)

    @property
    def hired_count(self):
        return self.applications.filter(status=Application.HIRED).count()


class Application(models.Model):
    APPLIED, SHORTLISTED, INTERVIEW, OFFER, HIRED, REJECTED, WITHDRAWN = (
        'applied', 'shortlisted', 'interview', 'offer', 'hired', 'rejected', 'withdrawn')
    STATUS_CHOICES = [(APPLIED, 'Reçue'), (SHORTLISTED, 'Présélectionnée'), (INTERVIEW, 'Entretien'),
                      (OFFER, 'Proposition envoyée'), (HIRED, 'Embauché'), (REJECTED, 'Non retenue'),
                      (WITHDRAWN, 'Retirée')]
    OPEN_STATES = (APPLIED, SHORTLISTED, INTERVIEW, OFFER)
    # étapes que le recruteur peut choisir à la main (OFFER et HIRED passent par une proposition)
    MOVES = {APPLIED: (SHORTLISTED, REJECTED), SHORTLISTED: (INTERVIEW, REJECTED), INTERVIEW: (REJECTED,),
             OFFER: (), HIRED: (), REJECTED: (), WITHDRAWN: ()}

    offer = models.ForeignKey(JobOffer, on_delete=models.CASCADE, related_name='applications')
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='applications')
    cover_letter = models.TextField('message au recruteur', blank=True)
    status = models.CharField('statut', max_length=12, choices=STATUS_CHOICES, default=APPLIED)
    interview_at = models.DateTimeField('entretien le', null=True, blank=True)
    note = models.TextField('note interne du recruteur', blank=True)     # jamais montrée au candidat
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [models.UniqueConstraint(fields=['offer', 'candidate'], name='uniq_application_per_offer')]

    def __str__(self):
        return f'Candidature de {self.candidate} – {self.offer}'

    @property
    def is_open(self):
        return self.status in self.OPEN_STATES


class JobProposal(models.Model):
    """Proposition d'embauche envoyée par un recruteur : le candidat l'accepte ou la refuse avant expiration.
    En l'acceptant, il est rattaché à l'hôtel et son contrat est créé avec ces conditions."""
    PENDING, ACCEPTED, DECLINED, CANCELLED, EXPIRED = 'pending', 'accepted', 'declined', 'cancelled', 'expired'
    STATUS_CHOICES = [(PENDING, 'En attente de réponse'), (ACCEPTED, 'Acceptée'), (DECLINED, 'Refusée'),
                      (CANCELLED, 'Annulée'), (EXPIRED, 'Expirée')]

    hotel = models.ForeignKey('gestion_hotel.Hotel', on_delete=models.CASCADE, related_name='job_proposals')
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='job_proposals')
    application = models.ForeignKey(Application, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='proposals')
    role = models.CharField('métier', max_length=20)
    position = models.CharField('poste', max_length=100)
    contract_type = models.CharField('contrat', max_length=8, choices=Contract.TYPE_CHOICES, default=Contract.CDI)
    base_salary = models.DecimalField('salaire brut mensuel (TND)', max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(0)])
    weekly_hours = models.PositiveSmallIntegerField('heures par semaine', default=48,
                                                    validators=[MinValueValidator(1), MaxValueValidator(60)])
    start_date = models.DateField('prise de poste')
    end_date = models.DateField('fin du contrat', null=True, blank=True,
                                help_text='Obligatoire pour un CDD, un contrat saisonnier ou un stage.')
    message = models.TextField('message au candidat', blank=True)
    expires_on = models.DateField('réponse attendue avant le')
    status = models.CharField('statut', max_length=10, choices=STATUS_CHOICES, default=PENDING)
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Proposition {self.position} – {self.hotel.name} pour {self.candidate}'

    def clean(self):
        if self.contract_type in Contract.LIMITED and not self.end_date:
            raise ValidationError({'end_date': 'Indiquez la fin de ce contrat.'})
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'La fin doit être après la prise de poste.'})
        if self.expires_on and self.expires_on < timezone.localdate():
            raise ValidationError({'expires_on': 'La date de réponse est déjà passée.'})

    @property
    def is_expired(self):
        return self.status == self.PENDING and self.expires_on < timezone.localdate()

    @property
    def role_label(self):
        from account.models import ROLE_CHOICES
        return dict(ROLE_CHOICES).get(self.role, self.role)


class Employment(models.Model):
    """Historique : qui a travaillé où, à quel poste, de quand à quand."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='employments')
    hotel = models.ForeignKey('gestion_hotel.Hotel', on_delete=models.CASCADE, related_name='employments')
    role = models.CharField('métier', max_length=20)
    position = models.CharField('poste', max_length=100)
    start = models.DateField('début')
    end = models.DateField('fin', null=True, blank=True)
    end_reason = models.CharField('motif de fin', max_length=200, blank=True)

    class Meta:
        ordering = ['-start']

    def __str__(self):
        return f'{self.user} – {self.position} à {self.hotel.name}'


def on_leave_ids(day=None):
    """Identifiants des employés absents (congé accepté) ce jour-là."""
    return Leave.objects.on(day or timezone.localdate()).values_list('user_id', flat=True)


def next_months(n, start=None):
    """Les n premiers jours de mois à partir de `start` (en remontant le temps)."""
    d = month_start(start or timezone.localdate())
    out = []
    for _ in range(n):
        out.append(d)
        d = month_start(d - timedelta(days=1))
    return out


__all__ = ['Contract', 'Payslip', 'Leave', 'StaffProfile', 'Experience', 'JobOffer', 'Application',
           'JobProposal', 'Employment', 'CNSS_EMPLOYEE_RATE', 'money', 'month_start', 'month_end',
           'on_leave_ids', 'next_months', 'date']
