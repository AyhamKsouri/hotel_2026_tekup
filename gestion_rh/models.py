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


__all__ = ['Contract', 'Payslip', 'Leave', 'CNSS_EMPLOYEE_RATE', 'money', 'month_start', 'month_end',
           'on_leave_ids', 'next_months', 'date']
