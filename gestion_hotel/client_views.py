"""Site client : parcourir les hôtels (sans compte), voir un hôtel et ses chambres, réserver (avec compte).

Parcourir est public : on choisit un hôtel avant de créer un compte, comme sur tout site d'hôtel.
Seule la réservation demande d'être connecté en tant que client.
"""
from urllib.parse import quote_plus

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from account.decorators import role_required
from account.models import ROLE_CLIENT
from gestion_rooms.models import Booking

from . import catalog
from .booking import BookingForm, create_booking
from .models import Hotel

FREE_UNDER_AGE = 11
SORTS = [('', 'Recommandés'), ('price', 'Prix croissant'), ('price_desc', 'Prix décroissant'),
         ('stars', 'Étoiles'), ('name', 'Nom')]


def _published():
    return (Hotel.objects.public()
            .prefetch_related('gallery', 'services', 'plans', 'amenities', 'type_details'))


def client_hotels(request):
    """Tous les hôtels du groupe, avec filtres (ville, équipements, étoiles) et tri."""
    hotels = _published()
    city, q = request.GET.get('city', ''), (request.GET.get('q') or '').strip()
    wanted = [a for a in request.GET.getlist('a') if a in catalog.AMENITIES]
    stars = request.GET.get('stars', '')
    if city:
        hotels = hotels.filter(city=city)
    if q:
        hotels = hotels.filter(Q(name__icontains=q) | Q(city__icontains=q) | Q(description__icontains=q))
    for a in wanted:
        hotels = hotels.filter(amenities__kind=a)
    if stars.isdigit():
        hotels = hotels.filter(stars__gte=int(stars))
    hotels = list(hotels.annotate(n_events=Count('events', filter=Q(events__start__gte=timezone.now()),
                                                 distinct=True)))
    for h in hotels:
        h.cover = h.cover_url()
        h.price_from = h.min_price()
    sort = request.GET.get('sort', '')
    if sort == 'price':
        hotels.sort(key=lambda h: (h.price_from is None, h.price_from or 0))
    elif sort == 'price_desc':
        hotels.sort(key=lambda h: -(h.price_from or 0))
    elif sort == 'stars':
        hotels.sort(key=lambda h: -h.stars)
    elif sort == 'name':
        hotels.sort(key=lambda h: h.name)
    else:                                   # recommandés : photos et événements d'abord
        hotels.sort(key=lambda h: (not h.cover, -h.n_events, -h.stars))
    return render(request, 'hotels/client_list.html', {
        'hotels': hotels, 'city': city, 'q': q, 'wanted': wanted, 'stars': stars, 'sort': sort, 'sorts': SORTS,
        'cities': Hotel.objects.public().values_list('city', flat=True).distinct()
        .order_by('city'),
        'amenity_filters': [(k, catalog.AMENITIES[k][0], catalog.AMENITIES[k][2])
                            for k in ('pool', 'beach', 'spa', 'hammam', 'kids_club', 'gym', 'parking', 'wifi')],
        'filtered': bool(city or q or wanted or stars)})


def _types(hotel):
    """Types de chambres proposés, avec leur photo et leur fiche descriptive."""
    images, info = hotel.type_images(), hotel.type_info()
    out = []
    for key, label, count, price, cap in hotel.room_types():
        out.append({'key': key, 'label': label, 'title': catalog.ROOM_TITLES[key], 'count': count, 'price': price,
                    'capacity': cap,
                    'image': images.get(key), 'info': info.get(key)})
    return out


def client_hotel_detail(request, pk):
    hotel = Hotel.objects.filter(pk=pk, completed_step__gte=3).first()
    preview = False
    if hotel is None or not hotel.is_public:
        # le propriétaire (et le super-administrateur) voient l'aperçu d'un hôtel pas encore validé
        u = request.user
        if hotel is None or not (u.is_authenticated and (u.is_superuser or hotel.owner_id == u.pk)):
            raise Http404
        preview = True
    gallery = [g.image.url for g in hotel.gallery.all()]
    return render(request, 'hotels/client_detail.html', {
        'hotel': hotel, 'gallery': gallery, 'mosaic_n': min(len(gallery), 5), 'types': _types(hotel),
        'amenities': hotel.amenity_list(),
        'plans': hotel.plans.all(), 'services': hotel.services.all(),
        'events': hotel.events.filter(start__gte=timezone.now()).order_by('start')[:6],
        'menu_today': hotel.menus.filter(date=timezone.localdate()).order_by('category', 'name'),
        'map_url': 'https://www.google.com/maps/search/?api=1&query='
                   + quote_plus(f'{hotel.name}, {hotel.address}, {hotel.city}, {hotel.country}'),
        'price_from': hotel.min_price(), 'preview': preview})


def client_room_type(request, pk, category):
    """Fiche d'un type de chambre : photo, lits, surface, vue, équipements, prix."""
    hotel = get_object_or_404(_published(), pk=pk)
    types = _types(hotel)
    current = next((t for t in types if t['key'] == category), None)
    if current is None:
        raise Http404
    return render(request, 'hotels/client_room.html', {
        'hotel': hotel, 't': current, 'others': [t for t in types if t['key'] != category],
        'plans': hotel.plans.all(), 'amenities': hotel.amenity_list()})


@role_required(ROLE_CLIENT)
def client_hotel_book(request, pk):
    hotel = get_object_or_404(_published(), pk=pk)
    posting = request.method == 'POST'
    wanted_type = request.GET.get('type', '')
    form = BookingForm(request.POST if posting else None, hotel=hotel,
                       initial={'full_name': request.user.full_name, 'persons': 2, 'rooms_count': 1,
                                'booking_type': Booking.FAMILY if wanted_type == 'family' else Booking.COUPLE,
                                'plan': hotel.plans.first()})
    if posting and form.is_valid():
        try:
            booking = create_booking(hotel, request.user, form)
        except ValidationError as e:
            form.add_error(None, e.messages[0])
        else:
            messages.success(request, f'Réservation envoyée à {hotel.name} — total {booking.total} TND. '
                                      f'La réception va la confirmer.')
            return redirect('client_reservations')

    types = []
    for t in _types(hotel):
        types.append({'key': t['key'], 'label': t['label'], 'count': t['count'], 'price': float(t['price']),
                      'capacity': t['capacity'], 'image': t['image'].url if t['image'] else ''})
    data = {
        'types': types, 'freeAge': FREE_UNDER_AGE,
        'services': [{'id': s.pk, 'name': s.name, 'price': float(s.price), 'billing': s.billing}
                     for s in form.hotel_services],
        'plans': [{'id': p.pk, 'name': p.name, 'supplement': float(p.supplement)} for p in hotel.plans.all()],
        'initial': {'rooms': request.POST.getlist('room_type') if posting else
                    ([wanted_type] if wanted_type in {t['key'] for t in types} else []),
                    'ages': request.POST.getlist('child_age') if posting else [],
                    'services': request.POST.getlist('services') if posting else []},
    }
    return render(request, 'hotels/client_book.html', {
        'hotel': hotel, 'form': form, 'data': data, 'services': form.hotel_services,
        'checked': set(request.POST.getlist('services')) if posting else set(), 'types': types})
