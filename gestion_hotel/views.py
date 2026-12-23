"""Événements (soirées, galas, excursions…) et restaurant, côté admin et côté client."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from account import crud
from account.decorators import role_required
from account.models import ROLE_ADMIN

from .catalog import EVENT_CATEGORIES
from .forms import EventForm
from .models import Event, Hotel


def _my_events(user):
    """Un administrateur ne gère que les événements de SES hôtels (le super-administrateur : tous)."""
    qs = Event.objects.select_related('hotel')
    return qs if user.is_superuser else qs.filter(hotel__owner=user)


@role_required(ROLE_ADMIN)
def event_list(request):
    now = timezone.now()
    tab = 'past' if request.GET.get('tab') == 'past' else 'upcoming'
    qs = _my_events(request.user)
    upcoming, past = qs.filter(start__gte=now).order_by('start'), qs.filter(start__lt=now).order_by('-start')
    page, page_query = crud.paginate(request, upcoming if tab == 'upcoming' else past, 12)
    return render(request, 'events/admin_list.html', {
        'page': page, 'page_query': page_query, 'tab': tab,
        'counts': {'upcoming': upcoming.count(), 'past': past.count()}})


def _event_form(request, instance=None):
    form = EventForm(request.POST or None, request.FILES or None, instance=instance, user=request.user)
    if request.method == 'POST' and form.is_valid():
        ev = form.save()
        messages.success(request, f'« {ev.title} » est en ligne : les clients le voient sur la page de '
                                  f'{ev.hotel.name} et dans « Événements ».')
        return redirect('event_list')
    return render(request, 'events/form.html', {
        'form': crud.bootstrapify(form), 'event': instance,
        'title': 'Modifier l\'événement' if instance else 'Nouvel événement'})


@role_required(ROLE_ADMIN)
def event_add(request):
    return _event_form(request)


@role_required(ROLE_ADMIN)
def event_edit(request, pk):
    return _event_form(request, get_object_or_404(_my_events(request.user), pk=pk))


@role_required(ROLE_ADMIN)
def event_delete(request, pk):
    return crud.delete_page(request, model=Event, pk=pk, success_url='event_list',
                            label=lambda e: e.title, queryset=_my_events(request.user))


def client_events(request):
    """Événements à venir de tout le groupe (page publique), filtrables par hôtel et par type."""
    events = (Event.objects.filter(start__gte=timezone.now(), hotel__completed_step__gte=3)
              .select_related('hotel').order_by('start'))
    hotel, cat = request.GET.get('hotel', ''), request.GET.get('type', '')
    if hotel.isdigit():
        events = events.filter(hotel_id=hotel)
    if cat in EVENT_CATEGORIES:
        events = events.filter(category=cat)
    events = list(events[:60])
    return render(request, 'hotels/client_events.html', {
        'featured': events[0] if events else None, 'events': events[1:], 'hotel': hotel, 'type': cat,
        'hotels': Hotel.objects.filter(completed_step__gte=3, events__start__gte=timezone.now())
        .distinct().order_by('name'),
        'types': [(k, v[0]) for k, v in EVENT_CATEGORIES.items()]})


def client_menu(request):
    """Menu du jour de chaque hôtel du groupe (page publique)."""
    from gestion_repas.models import Menu
    menus = (Menu.objects.filter(date=timezone.localdate(), hotel__completed_step__gte=3)
             .select_related('hotel').order_by('hotel__name', 'category', 'name'))
    groups = {}
    for m in menus:
        groups.setdefault(m.hotel, []).append(m)
    return render(request, 'hotels/client_menu.html', {
        'groups': groups.items(), 'today': timezone.localdate(),
        'hotels_without_menu': Hotel.objects.filter(completed_step__gte=3).exclude(
            pk__in=[h.pk for h in groups]).order_by('name')})
