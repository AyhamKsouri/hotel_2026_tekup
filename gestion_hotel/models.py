import datetime

from django.db import models

from account.storage import private_storage

from . import catalog


def event_image_path(instance, filename):
    return f'events/{instance.hotel_id or 0}/{filename}'


class Event(models.Model):
    # null=True seulement pour les anciennes lignes : le formulaire exige un hôtel
    hotel = models.ForeignKey('Hotel', null=True, blank=True, on_delete=models.CASCADE,
                              related_name='events', verbose_name='hôtel')
    title = models.CharField('titre', max_length=150)
    category = models.CharField('type d\'événement', max_length=12, choices=catalog.EVENT_CATEGORY_CHOICES,
                                default='soiree')
    image = models.ImageField('affiche ou photo', upload_to=event_image_path, blank=True)
    description = models.TextField(blank=True)
    start = models.DateTimeField('début')
    end = models.DateTimeField('fin', null=True, blank=True)
    location = models.CharField('lieu', max_length=150)
    capacity = models.PositiveIntegerField('capacité', default=50)
    price = models.DecimalField('prix', max_digits=8, decimal_places=2, default=0)

    class Meta:
        ordering = ['start']

    def __str__(self):
        return self.title

    @property
    def icon(self):
        return catalog.EVENT_CATEGORIES.get(self.category, ('', 'bi-calendar-event'))[1]

    @property
    def is_free(self):
        return not self.price


# ======================================================================
# Hôtels créés par un administrateur via l'assistant en 3 étapes
# ======================================================================
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator

from account.models import phone_validator

MAX_ROOMS_PER_TYPE = 300


def hotel_image_path(instance, filename):
    return f'hotels/{instance.owner_id}/{filename}'


class HotelQuerySet(models.QuerySet):
    def public(self):
        """Hôtels visibles des clients : terminés ET validés par le super-administrateur."""
        return self.filter(completed_step__gte=3, status=Hotel.APPROVED)


class Hotel(models.Model):
    """Un hôtel appartient à l'administrateur qui l'a créé.

    `completed_step` : dernière étape validée (0 = rien, 3 = hôtel terminé).
    L'hôtel est créé dès l'étape 1 (brouillon) car les images de l'étape 2
    ne peuvent pas être conservées en session.
    """
    # --- vérification par le super-administrateur (l'hôtel existe-t-il vraiment ?)
    DRAFT, PENDING, CHANGES, REJECTED, APPROVED, SUSPENDED = (
        'draft', 'pending', 'changes', 'rejected', 'approved', 'suspended')
    STATUS_CHOICES = [(DRAFT, 'Brouillon'), (PENDING, 'En attente de validation'),
                      (CHANGES, 'Modifications demandées'), (REJECTED, 'Refusé'), (APPROVED, 'Validé'),
                      (SUSPENDED, 'Suspendu')]

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name='hotels', verbose_name='administrateur')
    completed_step = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    # un hôtel créé dans l'assistant part en brouillon (voir hotel_views) ; un hôtel créé par le code
    # (données de démo, super-administrateur) est validé d'office
    status = models.CharField('statut', max_length=10, choices=STATUS_CHOICES, default=APPROVED)
    latitude = models.DecimalField('latitude', max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField('longitude', max_digits=9, decimal_places=6, null=True, blank=True)
    submitted_at = models.DateTimeField('envoyé pour validation le', null=True, blank=True)
    reviewed_at = models.DateTimeField('examiné le', null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='+', verbose_name='examiné par')
    review_note = models.TextField('message du super-administrateur', blank=True)

    # --- Étape 1 : informations générales
    name = models.CharField("nom de l'hôtel", max_length=150)
    phone = models.CharField('numéro de téléphone', max_length=16, validators=[phone_validator])
    stars = models.PositiveSmallIntegerField(
        "nombre d'étoiles", validators=[MinValueValidator(1), MaxValueValidator(5)], default=3)
    country = models.CharField('pays', max_length=80)
    city = models.CharField('ville', max_length=80)
    address = models.CharField('adresse', max_length=255)
    description = models.TextField('description', blank=True)
    check_in_from = models.TimeField('arrivée à partir de', default=datetime.time(14, 0))
    check_out_until = models.TimeField('départ avant', default=datetime.time(12, 0))

    # --- Étape 2 : chambres
    image_normal = models.ImageField('image chambre normale', upload_to=hotel_image_path, blank=True)
    image_vip = models.ImageField('image chambre VIP', upload_to=hotel_image_path, blank=True)
    image_couple = models.ImageField('image chambre couple', upload_to=hotel_image_path, blank=True)
    image_family = models.ImageField('image chambre familiale', upload_to=hotel_image_path, blank=True)
    count_normal = models.PositiveSmallIntegerField('nombre de chambres normales', default=0,
                                                    validators=[MaxValueValidator(MAX_ROOMS_PER_TYPE)])
    count_vip = models.PositiveSmallIntegerField('nombre de chambres VIP', default=0,
                                                 validators=[MaxValueValidator(MAX_ROOMS_PER_TYPE)])
    count_couple = models.PositiveSmallIntegerField('nombre de chambres couple', default=0,
                                                    validators=[MaxValueValidator(MAX_ROOMS_PER_TYPE)])
    count_family = models.PositiveSmallIntegerField('nombre de chambres familiales', default=0,
                                                    validators=[MaxValueValidator(MAX_ROOMS_PER_TYPE)])

    # --- Étape 3 : prix par type de chambre (par nuit, TND)
    price_normal = models.DecimalField('prix chambre normale', max_digits=8, decimal_places=2, null=True, blank=True)
    price_vip = models.DecimalField('prix chambre VIP', max_digits=8, decimal_places=2, null=True, blank=True)
    price_couple = models.DecimalField('prix chambre couple', max_digits=8, decimal_places=2, null=True, blank=True)
    price_family = models.DecimalField('prix chambre familiale', max_digits=8, decimal_places=2, null=True, blank=True)

    objects = HotelQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    @property
    def is_public(self):
        return self.is_complete and self.status == self.APPROVED

    @property
    def can_submit_review(self):
        return self.is_complete and self.status in (self.DRAFT, self.CHANGES, self.REJECTED)

    def review_checklist(self):
        """Ce qu'il faut fournir avant d'envoyer l'hôtel au super-administrateur : (fait, libellé)."""
        return [
            (bool(self.description and len(self.description) >= 80), 'Une description d\'au moins 80 caractères'),
            (self.gallery.count() >= 3, 'Au moins 3 photos de l\'hôtel'),
            (self.latitude is not None and self.longitude is not None, 'La position sur la carte (latitude, longitude)'),
            (self.documents.exists(), 'Au moins une pièce justificative (registre de commerce ou licence touristique)'),
        ]

    def map_url(self):
        if self.latitude is None or self.longitude is None:
            return ''
        return f'https://www.openstreetmap.org/?mlat={self.latitude}&mlon={self.longitude}#map=16/{self.latitude}/{self.longitude}'

    def map_embed_url(self):
        if self.latitude is None or self.longitude is None:
            return ''
        lat, lon, d = float(self.latitude), float(self.longitude), 0.006
        return (f'https://www.openstreetmap.org/export/embed.html?bbox={lon - d}%2C{lat - d}%2C{lon + d}%2C{lat + d}'
                f'&layer=mapnik&marker={lat}%2C{lon}')

    def _room_counts(self):
        """Nombre réel de chambres par type. Avant la fin de l'assistant (aucune chambre générée),
        on reprend les nombres saisis à l'étape 2. Ensuite, ce sont les chambres qui font foi :
        l'admin peut en ajouter ou en retirer et les compteurs saisis ne seraient plus justes."""
        if not self.pk or not self.is_complete:
            return {'normal': self.count_normal, 'vip': self.count_vip,
                    'couple': self.count_couple, 'family': self.count_family}
        if not hasattr(self, '_counts_cache'):
            from django.db.models import Count
            rows = self.rooms.values('category').annotate(n=Count('id'))
            self._counts_cache = {r['category']: r['n'] for r in rows}
        return self._counts_cache

    @property
    def total_rooms(self):
        """Nombre total de chambres, toujours calculé côté serveur."""
        return sum(self._room_counts().values())

    @property
    def is_complete(self):
        return self.completed_step >= 3

    @property
    def next_step(self):
        return min(self.completed_step + 1, 3)

    def type_images(self):
        return {'normal': self.image_normal, 'vip': self.image_vip,
                'couple': self.image_couple, 'family': self.image_family}

    def slides(self):
        """Diaporama client : photos de l'hôtel puis photo de chaque type de chambre."""
        out = [{'url': g.image.url, 'caption': ''} for g in self.gallery.all()]
        labels = {'normal': 'Chambre normale', 'vip': 'Chambre VIP',
                  'couple': 'Chambre couple', 'family': 'Chambre familiale'}
        for key, img in self.type_images().items():
            if img:
                out.append({'url': img.url, 'caption': labels[key]})
        return out

    def type_info(self):
        """{catégorie: RoomType} : la fiche descriptive de chaque type (lits, vue, équipements…)."""
        if not self.pk:
            return {}
        if not hasattr(self, '_type_info_cache'):
            self._type_info_cache = {t.category: t for t in self.type_details.all()}
        return self._type_info_cache

    def room_types(self):
        """[(clé Room.category, libellé, nombre, prix, capacité)] pour les types utilisés."""
        counts, info = self._room_counts(), self.type_info()
        rows = []
        for key, label, price in (('normal', 'Normale', self.price_normal), ('vip', 'VIP', self.price_vip),
                                  ('couple', 'Couple', self.price_couple),
                                  ('family', 'Familiale', self.price_family)):
            cap = info[key].capacity if key in info else catalog.DEFAULT_CAPACITY[key]
            rows.append((key, label, counts.get(key, 0), price, cap))
        return [r for r in rows if r[2] > 0]

    def min_price(self):
        return min((t[3] for t in self.room_types() if t[3] is not None), default=None)

    def cover_url(self):
        """Photo principale : la première de la galerie, sinon celle d'un type de chambre."""
        first = next(iter(self.gallery.all()), None)
        if first:
            return first.image.url
        img = next((i for i in self.type_images().values() if i), None)
        return img.url if img else ''

    def amenity_list(self):
        """Équipements de l'hôtel dans l'ordre du catalogue, avec leur libellé et leur icône."""
        order = list(catalog.AMENITIES)
        items = sorted(self.amenities.all(), key=lambda a: order.index(a.kind))
        return items

    def headline_amenities(self):
        return [a for a in self.amenity_list() if a.kind in catalog.HEADLINE_AMENITIES][:4]

    def breakfast_included(self):
        """Vrai si une formule avec petit-déjeuner ne coûte rien de plus que la chambre."""
        return any(p.board != 'room_only' and not p.supplement for p in self.plans.all())


class HotelService(models.Model):
    PER_STAY, PER_NIGHT, PER_PERSON = 'stay', 'night', 'person'
    BILLING_CHOICES = [(PER_STAY, 'par séjour'), (PER_NIGHT, 'par nuit'), (PER_PERSON, 'par personne')]

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='services')
    name = models.CharField('service', max_length=100)
    price = models.DecimalField('prix (TND)', max_digits=8, decimal_places=2,
                                validators=[MinValueValidator(0)], help_text='0 = gratuit')
    billing = models.CharField('facturation', max_length=8, choices=BILLING_CHOICES, default=PER_STAY)

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['hotel', 'name'], name='uniq_service_per_hotel')]

    def __str__(self):
        return f'{self.name} – {self.price} TND'


class BookingPlan(models.Model):
    """Formule de réservation (ex. petit-déjeuner inclus, demi-pension…)."""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='plans')
    board = models.CharField('repas compris', max_length=14, choices=catalog.BOARD_CHOICES, default='room_only')
    name = models.CharField('formule', max_length=100)
    description = models.CharField(max_length=200, blank=True)
    supplement = models.DecimalField('supplément / nuit (TND)', max_digits=8, decimal_places=2, default=0,
                                     validators=[MinValueValidator(0)],
                                     help_text='Ajouté au prix de la chambre. 0 = inclus dans le prix.')

    class Meta:
        ordering = ['supplement', 'id']
        constraints = [models.UniqueConstraint(fields=['hotel', 'name'], name='uniq_plan_per_hotel')]

    def __str__(self):
        return self.name

    @property
    def meals(self):
        return catalog.BOARD_MEALS.get(self.board, ())


class HotelAmenity(models.Model):
    """Équipement présent dans l'hôtel (piscine, plage, Wi-Fi…), affiché aux clients avec une icône.
    À ne pas confondre avec HotelService : une option payante que le client ajoute à sa réservation."""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='amenities')
    kind = models.CharField('équipement', max_length=16, choices=catalog.AMENITY_CHOICES)
    quantity = models.PositiveSmallIntegerField('nombre', default=1)
    is_free = models.BooleanField('inclus dans le prix', default=True,
                                  help_text='Décochez si l\'équipement est payant sur place.')
    detail = models.CharField('précision', max_length=80, blank=True,
                              help_text='Ex. « chauffée en hiver », « 7 h – 19 h ».')

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['hotel', 'kind'], name='uniq_amenity_per_hotel')]

    def __str__(self):
        return self.text

    @property
    def text(self):
        return catalog.amenity_text(self.kind, self.quantity)

    @property
    def icon(self):
        return catalog.AMENITIES[self.kind][2]


class RoomType(models.Model):
    """Fiche descriptive d'un type de chambre d'un hôtel (lits, surface, vue, équipements).
    Le prix, le nombre et la photo restent sur l'hôtel (price_*, image_*), utilisés par la réservation."""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='type_details')
    category = models.CharField('type', max_length=10,
                                choices=[('normal', 'Normale'), ('vip', 'VIP'), ('couple', 'Couple'),
                                         ('family', 'Familiale')])
    capacity = models.PositiveSmallIntegerField('personnes au maximum', default=2,
                                                validators=[MinValueValidator(1), MaxValueValidator(6)])
    size_m2 = models.PositiveSmallIntegerField('surface (m²)', null=True, blank=True,
                                               validators=[MinValueValidator(8), MaxValueValidator(300)])
    bed = models.CharField('lits', max_length=16, choices=catalog.BED_CHOICES, default='double')
    view = models.CharField('vue', max_length=10, choices=catalog.VIEW_CHOICES, blank=True)
    features = models.JSONField('équipements de la chambre', default=list, blank=True)
    description = models.TextField('description', blank=True)

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['hotel', 'category'], name='uniq_roomtype_per_hotel')]

    def __str__(self):
        return f'{self.hotel.name} – {self.get_category_display()}'

    def feature_list(self):
        return [(catalog.ROOM_FEATURES[k][0], catalog.ROOM_FEATURES[k][1])
                for k in catalog.ROOM_FEATURES if k in (self.features or [])]


def hotel_doc_path(instance, filename):
    import uuid
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'bin'
    return f'hotel_docs/{instance.hotel_id}/{uuid.uuid4().hex}.{ext}'      # nom imprévisible


class HotelDocument(models.Model):
    """Pièce justificative envoyée par le propriétaire, vue seulement par lui et le super-administrateur."""
    KIND_CHOICES = [('registre', 'Registre de commerce'), ('licence', 'Licence ou classement touristique'),
                    ('cin', "Pièce d'identité du propriétaire"), ('autre', 'Autre justificatif')]
    hotel = models.ForeignKey('Hotel', on_delete=models.CASCADE, related_name='documents')
    kind = models.CharField('type de document', max_length=10, choices=KIND_CHOICES, default='registre')
    file = models.FileField('fichier', upload_to=hotel_doc_path, storage=private_storage)
    original_name = models.CharField(max_length=200, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['uploaded_at']

    def __str__(self):
        return f'{self.get_kind_display()} – {self.hotel.name}'


MAX_GALLERY_IMAGES = 20


class HotelImage(models.Model):
    """Photo de la galerie d'un hôtel précis."""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='gallery')
    image = models.ImageField('image', upload_to='hotels/gallery/')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'{self.hotel.name} – image {self.pk}'
