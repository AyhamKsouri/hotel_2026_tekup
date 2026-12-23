"""Fiche d'un hôtel terminé, en onglets, pour son administrateur (propriétaire) :

  Aperçu et photos · Informations · Chambres · Formules · Équipements et options

Avant cette fiche, un hôtel n'était plus modifiable après l'assistant (seule l'étape 1 l'était) :
impossible de changer un prix, d'ajouter des chambres, une formule ou la piscine.
"""
from django import forms
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from account.crud import bootstrapify
from account.decorators import role_required
from account.models import ROLE_ADMIN
from gestion_rooms.models import Reservation, Room

from .catalog import ROOM_TITLES_PLURAL
from .forecast import forecast
from .hotel_forms import COUNTRIES, PLAN_PRESETS, SERVICE_PRESETS, PlanFormSet, ServiceFormSet
from .manage_forms import AmenitiesForm, HotelSettingsForm, RoomTypeForm
from .models import MAX_GALLERY_IMAGES, Hotel

TABS = [('hotel_detail', 'Aperçu et photos', 'bi-grid'), ('hotel_info', 'Informations', 'bi-info-circle'),
        ('hotel_rooms', 'Chambres', 'bi-door-closed'), ('hotel_plans', 'Formules', 'bi-cup-hot'),
        ('hotel_amenities', 'Équipements et options', 'bi-stars'), ('hotel_verify', 'Vérification', 'bi-patch-check')]


def managed_hotel(request, pk):
    """Un hôtel terminé que cet admin dirige (tous pour le super-administrateur)."""
    return get_object_or_404(request.user.managed_hotels(), pk=pk)


def _render(request, hotel, tab, template, **ctx):
    return render(request, template, {'hotel': hotel, 'tab': tab, 'tabs': TABS, **ctx})


@role_required(ROLE_ADMIN)
def hotel_detail(request, pk):
    hotel = managed_hotel(request, pk)
    if not hotel.is_complete:
        return redirect('hotel_step', pk=hotel.pk, step=hotel.next_step)
    today = timezone.localdate()
    res = Reservation.objects.filter(room__hotel=hotel)
    rooms = hotel.rooms.count()
    in_house = res.filter(status=Reservation.CHECKED_IN).count()
    checks = [   # ce qu'il reste à remplir pour une fiche complète côté client
        (bool(hotel.description), 'Une description de l\'hôtel', 'hotel_info'),
        (hotel.gallery.count() >= 3, 'Au moins 3 photos de l\'hôtel', 'hotel_detail'),
        (hotel.amenities.exists(), 'Les équipements (piscine, Wi-Fi…)', 'hotel_amenities'),
        (len(hotel.type_info()) >= len(hotel.room_types()), 'La fiche de chaque type de chambre', 'hotel_rooms'),
        (hotel.staff.filter(role='rh', is_active=True).exists(), 'Un responsable RH pour gérer le personnel',
         'rh_employee_add'),
    ]
    return _render(request, hotel, 'hotel_detail', 'hotels/manage_overview.html',
                   types=hotel.room_types(), gallery=hotel.gallery.all(), max_images=MAX_GALLERY_IMAGES,
                   todo=[c for c in checks if not c[0]], forecast=forecast(hotel),
                   facts={'rooms': rooms, 'in_house': in_house,
                          'occupancy': round(100 * in_house / rooms) if rooms else 0,
                          'arrivals': res.filter(status=Reservation.CONFIRMED, check_in=today).count(),
                          'staff': hotel.staff.filter(is_active=True).count(),
                          'events': hotel.events.filter(start__gte=timezone.now()).count()})


@role_required(ROLE_ADMIN)
def hotel_info(request, pk):
    hotel = managed_hotel(request, pk)
    if not hotel.is_complete:
        return redirect('hotel_step', pk=hotel.pk, step=hotel.next_step)
    form = HotelSettingsForm(request.POST or None, instance=hotel)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Informations enregistrées.')
        return redirect('hotel_info', pk=hotel.pk)
    return _render(request, hotel, 'hotel_info', 'hotels/manage_info.html',
                   form=bootstrapify(form), countries=COUNTRIES)


@role_required(ROLE_ADMIN)
def hotel_rooms(request, pk):
    """Un formulaire par type de chambre ; on enregistre un type à la fois (bouton du type)."""
    hotel = managed_hotel(request, pk)
    if not hotel.is_complete:
        return redirect('hotel_step', pk=hotel.pk, step=hotel.next_step)
    posted = request.POST.get('category') if request.method == 'POST' else None
    forms_ = []
    for key, label in Room.CATEGORY_CHOICES:
        bound = posted == key
        f = RoomTypeForm(request.POST if bound else None, request.FILES if bound else None,
                         hotel=hotel, category=key)
        if bound and f.is_valid():
            f.save()
            messages.success(request, f'{ROOM_TITLES_PLURAL[key]} : enregistré.')
            return redirect(f'{request.path}#type-{key}')
        for name, field in f.fields.items():
            if name != 'features':
                field.widget.attrs.setdefault('class', 'form-select' if isinstance(field.widget, forms.Select)
                                              else 'form-control')
        status = dict(hotel.rooms.filter(category=key).values_list('status').annotate(n=Count('id')))
        forms_.append({'key': key, 'label': label, 'title': ROOM_TITLES_PLURAL[key], 'form': f, 'image': getattr(hotel, f'image_{key}'),
                       'count': f.current_count, 'offered': f.current_count > 0, 'open': bound,
                       'maintenance': status.get(Room.MAINTENANCE, 0)})
    return _render(request, hotel, 'hotel_rooms', 'hotels/manage_rooms.html', type_forms=forms_)


@role_required(ROLE_ADMIN)
def hotel_plans(request, pk):
    hotel = managed_hotel(request, pk)
    if not hotel.is_complete:
        return redirect('hotel_step', pk=hotel.pk, step=hotel.next_step)
    plans = PlanFormSet(request.POST or None, instance=hotel, prefix='plans')
    if request.method == 'POST' and plans.is_valid():
        plans.save()
        messages.success(request, 'Formules enregistrées.')
        return redirect('hotel_plans', pk=hotel.pk)
    for f in [*plans.forms, plans.empty_form]:
        bootstrapify(f)
    used = hotel.plans.annotate(n=Count('bookings')).values_list('pk', 'n')
    return _render(request, hotel, 'hotel_plans', 'hotels/manage_plans.html', plans=plans,
                   plan_presets=PLAN_PRESETS, used=dict(used))


@role_required(ROLE_ADMIN)
def hotel_amenities(request, pk):
    hotel = managed_hotel(request, pk)
    if not hotel.is_complete:
        return redirect('hotel_step', pk=hotel.pk, step=hotel.next_step)
    posting = request.method == 'POST'
    form = AmenitiesForm(request.POST if posting and 'amenities' in request.POST else None, hotel=hotel)
    services = ServiceFormSet(request.POST if posting and 'services' in request.POST else None,
                              instance=hotel, prefix='services')
    if posting and 'amenities' in request.POST and form.is_valid():
        form.save()
        messages.success(request, 'Équipements enregistrés.')
        return redirect('hotel_amenities', pk=hotel.pk)
    if posting and 'services' in request.POST and services.is_valid():
        services.save()
        messages.success(request, 'Options enregistrées.')
        return redirect(f'{request.path}#options')
    for f in [*services.forms, services.empty_form]:
        bootstrapify(f)
    return _render(request, hotel, 'hotel_amenities', 'hotels/manage_amenities.html', form=form,
                   services=services, service_presets=SERVICE_PRESETS)


__all__ = ['hotel_detail', 'hotel_info', 'hotel_rooms', 'hotel_plans', 'hotel_amenities', 'Hotel', 'Q']
