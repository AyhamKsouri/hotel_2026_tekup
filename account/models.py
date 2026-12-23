from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

ROLE_CLIENT = 'client'
ROLE_ADMIN = 'admin'
ROLE_RECEPTIONIST = 'receptionist'
ROLE_CLEANER = 'cleaner'
ROLE_CHEF = 'chef'
ROLE_HR = 'rh'

ROLE_CHOICES = [
    (ROLE_CLIENT, 'Client'),
    (ROLE_ADMIN, 'Administrateur'),
    (ROLE_HR, 'Ressources humaines'),
    (ROLE_RECEPTIONIST, 'Réceptionniste'),
    (ROLE_CLEANER, 'Agent de nettoyage'),
    (ROLE_CHEF, 'Chef cuisinier'),
]

# Hiérarchie des rôles (du plus large au plus restreint) :
#   super-administrateur (is_superuser) : tout le groupe, crée les administrateurs
#   administrateur (propriétaire) : SES hôtels ; il configure l'hôtel, supervise et nomme le RH
#   ressources humaines (RH) : le personnel de SON hôtel (comptes, contrats, paie, congés)
#   personnel d'exploitation : réception, cuisine, ménage, rattachés à UN hôtel
#   client : ses propres séjours
STAFF_ROLES = (ROLE_HR, ROLE_RECEPTIONIST, ROLE_CHEF, ROLE_CLEANER)      # rattachés à un hôtel
OPERATIONS_ROLES = (ROLE_RECEPTIONIST, ROLE_CHEF, ROLE_CLEANER)          # ceux que le RH gère

cin_validator = RegexValidator(r'^\d{8}$', 'Le CIN doit contenir exactement 8 chiffres.')
phone_validator = RegexValidator(
    r'^\+?\d{8,15}$', 'Téléphone invalide (8 à 15 chiffres, "+" autorisé au début).')


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("L'e-mail est obligatoire")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault('role', ROLE_CLIENT)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(role=ROLE_ADMIN, is_staff=True, is_superuser=True)
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    cin = models.CharField('CIN', max_length=8, unique=True, validators=[cin_validator])
    nom = models.CharField(max_length=100)
    prenom = models.CharField('prénom', max_length=100)
    telephone = models.CharField('téléphone', max_length=16, validators=[phone_validator])
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_CLIENT)
    # hôtel où travaille le réceptionniste (renseigné par l'administrateur)
    hotel = models.ForeignKey('gestion_hotel.Hotel', null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='staff', verbose_name='hôtel')
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)  # accès à /django-admin/
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['cin', 'nom', 'prenom', 'telephone']

    class Meta:
        ordering = ['nom', 'prenom']
        constraints = [
            # règle du groupe : un seul responsable RH en poste par hôtel (un ancien RH désactivé ne compte pas)
            models.UniqueConstraint(fields=['hotel'], condition=models.Q(role=ROLE_HR, is_active=True),
                                    name='un_seul_rh_actif_par_hotel',
                                    violation_error_message='Un seul RH par hôtel : cet hôtel a déjà un responsable RH.'),
        ]

    def __str__(self):
        return f'{self.prenom} {self.nom}'

    @property
    def full_name(self):
        return f'{self.prenom} {self.nom}'

    @property
    def is_hotel_staff(self):
        """RH, réceptionniste, chef ou agent de nettoyage : travaille dans UN hôtel."""
        return self.role in STAFF_ROLES

    @property
    def role_label(self):
        if self.is_superuser and self.role == ROLE_ADMIN:
            return 'Super-administrateur'
        return self.get_role_display()

    def managed_hotels(self):
        """Hôtels qu'un administrateur dirige (tous pour le super-administrateur)."""
        from gestion_hotel.models import Hotel
        if self.role != ROLE_ADMIN:
            return Hotel.objects.none()
        return Hotel.objects.all() if self.is_superuser else Hotel.objects.filter(owner=self)

    def hr_hotels(self):
        """Hôtels dont cet utilisateur gère le personnel : le sien pour un RH, les siens pour un admin."""
        from gestion_hotel.models import Hotel
        if self.role == ROLE_HR:
            return Hotel.objects.filter(pk=self.hotel_id) if self.hotel_id else Hotel.objects.none()
        if self.role == ROLE_ADMIN:
            return self.managed_hotels().filter(completed_step__gte=3)
        return Hotel.objects.none()

    def manageable_roles(self):
        """Rôles des comptes que cet utilisateur peut créer pour le personnel d'un hôtel."""
        if self.role == ROLE_HR:
            return OPERATIONS_ROLES
        if self.role == ROLE_ADMIN:
            return STAFF_ROLES
        return ()

    def clean(self):
        super().clean()
        if self.email:
            self.email = self.email.lower()

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.lower()
        super().save(*args, **kwargs)


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.message


def active_hr(hotel_id, exclude_pk=None):
    """Le responsable RH en poste dans cet hôtel. Règle du groupe : un seul par hôtel."""
    if not hotel_id:
        return None
    qs = User.objects.filter(role=ROLE_HR, hotel_id=hotel_id, is_active=True)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs.first()


def hr_taken_message(hotel, hr):
    return f'Un seul RH par hôtel : {hotel} a déjà un responsable RH en poste ({hr.full_name}).'
