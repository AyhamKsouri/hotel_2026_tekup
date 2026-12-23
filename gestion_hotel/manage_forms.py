"""Formulaires de la fiche d'un hôtel terminé (onglets Informations, Chambres, Équipements).

Après l'assistant de création, tout reste modifiable : infos, types de chambres (prix, nombre,
photo, lits, vue, équipements), formules, équipements de l'hôtel et options payantes.
"""
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction

from gestion_rooms.models import Reservation, Room

from . import catalog
from .hotel_forms import validate_image_size
from .models import MAX_ROOMS_PER_TYPE, Hotel, HotelAmenity, RoomType

ROOM_PREFIX = {Room.NORMAL: 'N', Room.VIP: 'V', Room.COUPLE: 'C', Room.FAMILY: 'F'}
TYPE_LABELS = dict(Room.CATEGORY_CHOICES)


class TimeInput(forms.TimeInput):
    input_type = 'time'

    def __init__(self, **kw):
        super().__init__(format='%H:%M', **kw)


class HotelSettingsForm(forms.ModelForm):
    class Meta:
        model = Hotel
        fields = ['name', 'phone', 'stars', 'country', 'city', 'address', 'description',
                  'check_in_from', 'check_out_until']
        widgets = {
            'stars': forms.Select(choices=[(n, '★' * n + f'  ({n})') for n in range(1, 6)]),
            'country': forms.TextInput(attrs={'list': 'countries', 'autocomplete': 'off'}),
            'phone': forms.TextInput(attrs={'inputmode': 'tel'}),
            'description': forms.Textarea(attrs={'rows': 6}),
            'check_in_from': TimeInput(), 'check_out_until': TimeInput(),
        }

    def clean_name(self):
        return self.cleaned_data['name'].strip()


class RoomTypeForm(forms.Form):
    """Un type de chambre d'un hôtel : ce que paie le client et ce qu'il trouvera dans la chambre."""
    price = forms.DecimalField(label='Prix par nuit (TND)', min_value=Decimal('0.01'), max_digits=8,
                               decimal_places=2, widget=forms.NumberInput(attrs={'step': '0.01'}))
    count = forms.IntegerField(label='Nombre de chambres', min_value=0, max_value=MAX_ROOMS_PER_TYPE,
                               help_text='Ajoute ou retire des chambres (seules les chambres jamais réservées '
                                         'peuvent être retirées).')
    capacity = forms.TypedChoiceField(label='Personnes au maximum', coerce=int,
                                      choices=[(n, str(n)) for n in range(1, 7)])
    bed = forms.ChoiceField(label='Lits', choices=catalog.BED_CHOICES)
    size_m2 = forms.IntegerField(label='Surface (m²)', min_value=8, max_value=300, required=False)
    view = forms.ChoiceField(label='Vue', choices=catalog.VIEW_CHOICES, required=False)
    features = forms.MultipleChoiceField(label='Dans la chambre', choices=catalog.ROOM_FEATURE_CHOICES,
                                         required=False,
                                         widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}))
    description = forms.CharField(label='Description', required=False,
                                  widget=forms.Textarea(attrs={'rows': 3, 'placeholder':
                                                               'Ce qui rend cette chambre agréable…'}))
    image = forms.ImageField(label='Photo', required=False, validators=[validate_image_size],
                             widget=forms.FileInput(attrs={'accept': 'image/*'}))

    def __init__(self, *args, hotel, category, **kwargs):
        self.hotel, self.category = hotel, category
        info = hotel.type_info().get(category)
        count = hotel.rooms.filter(category=category).count()
        initial = {
            'price': getattr(hotel, f'price_{category}'), 'count': count,
            'capacity': info.capacity if info else catalog.DEFAULT_CAPACITY[category],
            'bed': info.bed if info else ('two_doubles' if category == 'family' else 'double'),
            'size_m2': info.size_m2 if info else None, 'view': info.view if info else '',
            'features': info.features if info else ['aircon', 'wifi', 'tv'],
            'description': info.description if info else '',
        }
        kwargs.setdefault('initial', initial)
        kwargs.setdefault('prefix', category)
        super().__init__(*args, **kwargs)
        self.current_count = count
        if not getattr(hotel, f'image_{category}') :
            self.fields['image'].help_text = 'Les clients choisissent une chambre sur sa photo.'

    def clean(self):
        data = super().clean()
        new = data.get('count')
        if new is not None and new < self.current_count:
            removable = self._removable().count()
            if self.current_count - new > removable:
                self.add_error('count', f'Impossible de retirer {self.current_count - new} chambre(s) : seules '
                                        f'{removable} n\'ont jamais été réservées. Mettez les autres en '
                                        'maintenance depuis le tableau des chambres.')
        if new and not data.get('image') and not getattr(self.hotel, f'image_{self.category}'):
            self.add_error('image', 'Ajoutez une photo de ce type de chambre.')
        return data

    def _removable(self):
        return (self.hotel.rooms.filter(category=self.category, reservations__isnull=True)
                .order_by('-number'))

    @transaction.atomic
    def save(self):
        d, hotel, cat = self.cleaned_data, self.hotel, self.category
        old_price = getattr(hotel, f'price_{cat}')
        if old_price is not None and d['price'] != old_price:
            # les séjours déjà réservés gardent le prix convenu
            for res in Reservation.objects.filter(room__hotel=hotel, room__category=cat, price_override__isnull=True):
                res.price_override = Decimal(res.nights) * res.room.price_per_night
                res.save(update_fields=['price_override'])
        setattr(hotel, f'price_{cat}', d['price'])
        if d.get('image'):
            getattr(hotel, f'image_{cat}').save(d['image'].name, d['image'], save=False)
        hotel.save()
        hotel.rooms.filter(category=cat).update(price_per_night=d['price'], capacity=d['capacity'])

        # nombre de chambres
        if d['count'] > self.current_count:
            used = set(hotel.rooms.values_list('number', flat=True))
            prefix, n, new = ROOM_PREFIX[cat], 0, []
            while len(new) < d['count'] - self.current_count:
                n += 1
                number = f'{prefix}{n:03d}'
                if number not in used:
                    new.append(Room(hotel=hotel, number=number, category=cat, capacity=d['capacity'],
                                    price_per_night=d['price']))
            Room.objects.bulk_create(new)
        elif d['count'] < self.current_count:
            ids = list(self._removable().values_list('pk', flat=True)[:self.current_count - d['count']])
            Room.objects.filter(pk__in=ids).delete()
        setattr(hotel, f'count_{cat}', d['count'])          # garde l'assistant cohérent
        hotel.save(update_fields=[f'count_{cat}'])

        RoomType.objects.update_or_create(hotel=hotel, category=cat, defaults={
            'capacity': d['capacity'], 'bed': d['bed'], 'size_m2': d.get('size_m2'), 'view': d.get('view') or '',
            'features': d.get('features') or [], 'description': d.get('description', '')})
        for attr in ('_counts_cache', '_type_info_cache'):
            hotel.__dict__.pop(attr, None)
        return hotel


class AmenitiesForm(forms.Form):
    """Une ligne par équipement du catalogue : présent ? combien ? inclus ou payant ? précision."""

    def __init__(self, *args, hotel, **kwargs):
        super().__init__(*args, **kwargs)
        self.hotel = hotel
        have = {a.kind: a for a in hotel.amenities.all()}
        self.rows = []
        for kind, (label, _plural, icon, countable) in catalog.AMENITIES.items():
            a = have.get(kind)
            check = forms.CheckboxInput(attrs={'class': 'form-check-input'})
            self.fields[f'has_{kind}'] = forms.BooleanField(required=False, initial=bool(a), label=label,
                                                            widget=check)
            self.fields[f'qty_{kind}'] = forms.IntegerField(
                required=False, min_value=1, max_value=20, initial=a.quantity if a else 1,
                widget=forms.NumberInput(attrs={'class': 'form-control form-control-sm qty', 'min': 1, 'max': 20}))
            self.fields[f'free_{kind}'] = forms.BooleanField(
                required=False, initial=a.is_free if a else True,
                widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}))
            self.fields[f'detail_{kind}'] = forms.CharField(
                required=False, max_length=80, initial=a.detail if a else '',
                widget=forms.TextInput(attrs={'class': 'form-control form-control-sm',
                                              'placeholder': 'Précision (facultatif)'}))
            self.rows.append({'kind': kind, 'label': label, 'icon': icon, 'countable': countable,
                              'has': self[f'has_{kind}'], 'qty': self[f'qty_{kind}'],
                              'free': self[f'free_{kind}'], 'detail': self[f'detail_{kind}']})

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        for kind, (*_rest, countable) in catalog.AMENITIES.items():
            if d.get(f'has_{kind}'):
                HotelAmenity.objects.update_or_create(hotel=self.hotel, kind=kind, defaults={
                    'quantity': (d.get(f'qty_{kind}') or 1) if countable else 1,
                    'is_free': bool(d.get(f'free_{kind}')), 'detail': d.get(f'detail_{kind}', '').strip()})
            else:
                HotelAmenity.objects.filter(hotel=self.hotel, kind=kind).delete()


def type_label(cat):
    return TYPE_LABELS.get(cat, cat)


__all__ = ['HotelSettingsForm', 'RoomTypeForm', 'AmenitiesForm', 'ValidationError', 'type_label']
