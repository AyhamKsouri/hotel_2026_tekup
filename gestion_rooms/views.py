from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from account import crud
from account.decorators import hotel_staff_required, role_required
from account.models import ROLE_ADMIN, ROLE_CLEANER, ROLE_CLIENT, ROLE_RECEPTIONIST

from . import services
from .forms import CleaningTaskForm, InvoiceForm, RoomForm
from .reception_forms import PaymentForm
from .models import CleaningTask, Invoice, Reservation, Room

STAFF_FRONT = (ROLE_RECEPTIONIST, ROLE_ADMIN)


def front_desk(view=None, *, roles=STAFF_FRONT):
    """Vue de réception : rôle autorisé ET, pour un réceptionniste, un hôtel assigné.
    Un réceptionniste sans hôtel voit une page explicative (403) au lieu de listes vides."""
    def decorator(fn):
        @wraps(fn)
        def inner(request, *args, **kwargs):
            if request.user.role == ROLE_RECEPTIONIST and not request.user.hotel_id:
                return render(request, 'account/no_hotel.html', status=403)
            return fn(request, *args, **kwargs)
        return role_required(*roles)(inner)
    return decorator(view) if view else decorator


def safe_next(request, default):
    """Retour vers la page d'origine (paramètre « next ») si l'URL est locale."""
    nxt = request.POST.get('next') or request.GET.get('next')
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return nxt
    return default


def _money(v):
    from account.templatetags.ui import tnd
    return tnd(v)


def _own_hotel(qs, user, field):
    """Périmètre par rôle (`field` = chemin vers l'hôtel) : un réceptionniste ne voit que SON hôtel,
    un administrateur que les hôtels qu'il dirige, le super-administrateur tout le groupe."""
    if user.role == ROLE_RECEPTIONIST:
        return qs.filter(**{f'{field}_id': user.hotel_id})
    if user.role == ROLE_ADMIN and not user.is_superuser:
        return qs.filter(**{f'{field}__owner': user})
    return qs


def name_query(q, prefix=''):
    """Chaque mot doit se trouver dans le prénom, le nom, le CIN, l'e-mail ou le téléphone :
    « ali ben » trouve « Ali Ben Salah »."""
    cond = Q()
    for word in q.split():
        cond &= (Q(**{f'{prefix}prenom__icontains': word}) | Q(**{f'{prefix}nom__icontains': word})
                 | Q(**{f'{prefix}cin__icontains': word}) | Q(**{f'{prefix}email__icontains': word})
                 | Q(**{f'{prefix}telephone__icontains': word}))
    return cond


def reservation_query(q):
    """Recherche d'une réservation : client, CIN, numéro de chambre, ou numéro de réservation (#123)."""
    q = q.strip()
    if q.lstrip('#').isdigit():
        n = int(q.lstrip('#'))
        return Q(pk=n) | Q(booking_id=n) | Q(room__number__icontains=q.lstrip('#')) | Q(client__cin__icontains=q)
    return name_query(q, 'client__') | Q(room__number__iexact=q)


def hotel_choices(user):
    """Hôtels qu'un admin peut filtrer (rien pour le personnel : il n'a qu'un hôtel)."""
    if user.role != ROLE_ADMIN:
        return []
    return [(h.pk, h.name) for h in user.managed_hotels().filter(completed_step__gte=3).order_by('name')]


def _reservations(user):
    return _own_hotel(Reservation.objects.select_related('client', 'room'), user, 'room__hotel')


def _invoices(user):
    return _own_hotel(Invoice.objects.select_related('reservation__client', 'reservation__room'),
                      user, 'reservation__room__hotel')


def _rooms(user):
    return _own_hotel(Room.objects.all(), user, 'hotel')


def _cleaning(user):
    return _own_hotel(CleaningTask.objects.select_related('room', 'assigned_to'), user, 'room__hotel')


# ================================================================ ADMIN : chambres
def _admin_rooms(user):
    """Chambres des hôtels de cet admin (les chambres historiques sans hôtel : super-administrateur)."""
    rooms = Room.objects.select_related('hotel')
    return rooms if user.is_superuser else rooms.filter(hotel__owner=user)


@role_required(ROLE_ADMIN)
def room_list(request):
    qs = _admin_rooms(request.user).order_by('hotel__name', 'number')
    cat, hotel, q = request.GET.get('category'), request.GET.get('hotel'), (request.GET.get('q') or '').strip()
    if cat:
        qs = qs.filter(category=cat)
    if hotel:
        qs = qs.filter(hotel_id=hotel)
    if q:
        qs = qs.filter(number__icontains=q)
    filters = [{'name': 'category', 'value': cat, 'choices': Room.CATEGORY_CHOICES, 'label': 'Tous les types'}]
    if len(hotel_choices(request.user)) > 1:
        filters.insert(0, {'name': 'hotel', 'value': hotel, 'choices': hotel_choices(request.user),
                           'label': 'Tous les hôtels'})
    return crud.list_page(
        request, title='Chambres', queryset=qs, base_name='room', add_label='Ajouter une chambre',
        subtitle='Le prix d\'une chambre suit le prix de son type, réglé dans la fiche de l\'hôtel.',
        columns=[('Hôtel', lambda r: r.hotel.name if r.hotel_id else '—'),
                 ('N°', lambda r: r.number), ('Type', lambda r: r.get_category_display()),
                 ('Capacité', lambda r: r.get_capacity_display()),
                 ('Prix / nuit', lambda r: _money(r.price_per_night)),
                 ('Statut', lambda r: r.get_status_display())],
        links=[('Fiche', 'room_detail', None)],
        search=q, search_placeholder='Numéro de chambre', filters=filters)


def _price_from_type(room, form):
    """Une chambre coûte le prix de son type dans son hôtel (celui que paient les clients en ligne)."""
    if room.hotel_id:
        prices = {key: price for key, _l, _n, price, _c in room.hotel.room_types()}
        room.price_per_night = getattr(room.hotel, f'price_{room.category}') or prices.get(room.category) or 0


@role_required(ROLE_ADMIN)
def room_add(request):
    return crud.form_page(request, form_class=RoomForm, title='Nouvelle chambre', success_url='room_list',
                          form_kwargs={'user': request.user}, on_save=_price_from_type)


@role_required(ROLE_ADMIN)
def room_edit(request, pk):
    return crud.form_page(request, form_class=RoomForm, title='Modifier la chambre',
                          instance=get_object_or_404(_admin_rooms(request.user), pk=pk),
                          form_kwargs={'user': request.user}, success_url='room_list', on_save=_price_from_type)


@role_required(ROLE_ADMIN)
def room_delete(request, pk):
    from django.db.models import ProtectedError
    try:
        return crud.delete_page(request, model=Room, pk=pk, success_url='room_list', label=str,
                                queryset=_admin_rooms(request.user))
    except ProtectedError:
        messages.error(request, 'Impossible : cette chambre a des réservations.')
        return redirect('room_list')


# ================================================================ TABLEAU DES CHAMBRES (réception + admin)
def _board_hotel(request):
    """L'hôtel affiché : celui du réceptionniste, ou celui choisi par l'admin (?hotel=)."""
    if request.user.role == ROLE_RECEPTIONIST:
        return request.user.hotel
    hotels = request.user.managed_hotels().filter(completed_step__gte=3).order_by('name')
    chosen = request.GET.get('hotel')
    if chosen and chosen.isdigit():
        return get_object_or_404(hotels, pk=chosen)
    return hotels.first()


BOARD_STATES = [  # (clé, libellé, classe de couleur)
    ('available', 'Libre', 'free'), ('arriving', 'Arrivée aujourd\'hui', 'arriving'),
    ('occupied', 'Occupée', 'occupied'), ('leaving', 'Départ aujourd\'hui', 'leaving'),
    ('to_clean', 'À nettoyer', 'clean'), ('maintenance', 'Maintenance', 'maint'),
]


@front_desk
def room_availability(request):
    """« Chambres » : toutes les chambres de l'hôtel en un coup d'œil, comme le tableau des clés
    d'une réception. Pensé pour 300 chambres : tuiles compactes, compteurs cliquables, filtres."""
    hotel = _board_hotel(request)
    today = timezone.localdate()
    if hotel is None:
        return render(request, 'rooms/board.html', {'hotel': None, 'hotels': hotel_choices(request.user)})
    rooms = list(Room.objects.filter(hotel=hotel).order_by('number'))
    stays = (Reservation.objects.filter(room__hotel=hotel, status__in=[Reservation.CHECKED_IN, Reservation.CONFIRMED])
             .filter(Q(status=Reservation.CHECKED_IN) | Q(check_in=today)).select_related('client'))
    current = {r.room_id: r for r in stays if r.status == Reservation.CHECKED_IN}
    arriving = {r.room_id: r for r in stays if r.status == Reservation.CONFIRMED}
    tiles, counts = [], {k: 0 for k, *_ in BOARD_STATES}
    for room in rooms:
        res = current.get(room.pk)
        if room.status == Room.MAINTENANCE:
            state = 'maintenance'
        elif res and res.check_out <= today:
            state = 'leaving'
        elif res:
            state = 'occupied'
        elif room.status == Room.TO_CLEAN:
            state = 'to_clean'
        elif room.pk in arriving:
            state = 'arriving'
            res = arriving[room.pk]
        else:
            state = 'available'
        counts[state] += 1
        tiles.append({'room': room, 'state': state, 'res': res})

    st, cat, q = request.GET.get('status', ''), request.GET.get('category', ''), (request.GET.get('q') or '').strip()
    shown = [t for t in tiles if (not st or t['state'] == st) and (not cat or t['room'].category == cat)
             and (not q or q.lower() in t['room'].number.lower()
                  or (t['res'] and q.lower() in t['res'].client.full_name.lower()))]
    groups = []
    for key, label in Room.CATEGORY_CHOICES:
        items = [t for t in shown if t['room'].category == key]
        if items:
            groups.append({'label': label, 'tiles': items})
    return render(request, 'rooms/board.html', {
        'hotel': hotel, 'hotels': hotel_choices(request.user), 'groups': groups, 'shown': len(shown),
        'states': [(k, label, css, counts[k]) for k, label, css in BOARD_STATES], 'total': len(tiles),
        'status': st, 'category': cat, 'q': q, 'categories': Room.CATEGORY_CHOICES, 'today': today,
        'occupancy': round(100 * (counts['occupied'] + counts['leaving']) / len(tiles)) if tiles else 0,
    })


@front_desk
def room_detail(request, pk):
    """Fiche d'une chambre : séjour en cours, prochaines réservations, ménage, actions de statut."""
    room = get_object_or_404(_rooms(request.user).select_related('hotel'), pk=pk)
    today = timezone.localdate()
    res = room.reservations.select_related('client')
    current = res.filter(status=Reservation.CHECKED_IN).first()
    upcoming = (res.filter(status__in=[Reservation.PENDING, Reservation.CONFIRMED], check_out__gte=today)
                .order_by('check_in')[:8])
    history = res.filter(status=Reservation.CHECKED_OUT).order_by('-check_out')[:5]
    tasks = room.cleaning_tasks.select_related('assigned_to').order_by('-scheduled_for')[:5]
    info = room.hotel.type_info().get(room.category) if room.hotel_id else None
    return render(request, 'rooms/detail.html', {
        'room': room, 'current': current, 'upcoming': upcoming, 'history': history, 'tasks': tasks,
        'info': info, 'today': today, 'next': request.get_full_path(),
        'back': reverse('room_availability') + (f'?hotel={room.hotel_id}' if request.user.role == ROLE_ADMIN else ''),
    })


@front_desk
@require_POST
def room_mark(request, pk, status):
    room = get_object_or_404(_rooms(request.user), pk=pk)
    if status != Room.OCCUPIED and room.reservations.filter(status=Reservation.CHECKED_IN).exists():
        messages.error(request, f'Chambre {room.number} : un client y séjourne. Faites d\'abord son check-out.')
        return redirect('room_availability')
    room.status = status
    room.save(update_fields=['status'])
    messages.success(request, f'Chambre {room.number} : {room.get_status_display()}.')
    return redirect(safe_next(request, reverse('room_availability')))


# ================================================================ RÉCEPTIONNISTE : réservations
WHEN_CHOICES = [('today', 'Arrivées du jour'), ('late', 'Arrivées en retard'), ('in_house', 'En séjour'),
                ('leaving', 'Départs du jour'), ('upcoming', 'À venir'), ('past', 'Passées')]


def _when(qs, when, today):
    return {
        'today': qs.filter(status=Reservation.CONFIRMED, check_in=today),
        'late': qs.filter(status=Reservation.CONFIRMED, check_in__lt=today),
        'in_house': qs.filter(status=Reservation.CHECKED_IN),
        'leaving': qs.filter(status=Reservation.CHECKED_IN, check_out__lte=today),
        'upcoming': qs.filter(status__in=[Reservation.PENDING, Reservation.CONFIRMED], check_in__gt=today),
        'past': qs.filter(check_out__lt=today),
    }.get(when, qs)


@front_desk
def reservation_list(request):
    """Toutes les réservations, paginées, avec recherche (client, CIN, chambre, n°) et filtres :
    indispensable quand l'hôtel compte des centaines de séjours."""
    today = timezone.localdate()
    qs = _reservations(request.user).select_related('room__hotel')
    st, when, hotel = request.GET.get('status'), request.GET.get('when'), request.GET.get('hotel')
    q = (request.GET.get('q') or '').strip()
    if st:
        qs = qs.filter(status=st)
    if hotel:
        qs = qs.filter(room__hotel_id=hotel)
    if q:
        qs = qs.filter(reservation_query(q))
    qs = _when(qs, when, today)
    if when in ('today', 'in_house', 'leaving'):
        qs = qs.order_by('room__number')
    elif when == 'upcoming':
        qs = qs.order_by('check_in', 'room__number')
    filters = [{'name': 'when', 'value': when, 'choices': WHEN_CHOICES, 'label': 'Toutes les dates'},
               {'name': 'status', 'value': st, 'choices': Reservation.STATUS_CHOICES, 'label': 'Tous les statuts'}]
    hotels = hotel_choices(request.user)
    if len(hotels) > 1:
        filters.insert(0, {'name': 'hotel', 'value': hotel, 'choices': hotels, 'label': 'Tous les hôtels'})
    columns = [('#', lambda r: r.pk), ('Client', lambda r: r.client.full_name),
               ('Chambre', lambda r: r.room.number)]
    if request.user.role == ROLE_ADMIN:
        columns.append(('Hôtel', lambda r: r.room.hotel.name if r.room.hotel_id else '—'))
    return crud.list_page(
        request, title='Réservations', queryset=qs, base_name='reservation',
        subtitle='Cherchez un client, un CIN, un numéro de chambre ou de réservation.',
        search=q, search_placeholder='Client, CIN, chambre ou n° de réservation', filters=filters,
        add_label='Réserver au comptoir', delete=request.user.role == ROLE_ADMIN,
        edit_if=lambda r: r.status in (Reservation.PENDING, Reservation.CONFIRMED, Reservation.CHECKED_IN),
        columns=columns + [
                 ('Arrivée', lambda r: r.check_in.strftime('%d/%m/%Y')),
                 ('Départ', lambda r: r.check_out.strftime('%d/%m/%Y')),
                 ('Total', lambda r: _money(r.total)), ('Statut', lambda r: r.get_status_display())],
        extra_actions=[
            ('Confirmer', 'reservation_confirm', lambda r: r.status == Reservation.PENDING),
            ('Check-in', 'reservation_checkin',
             lambda r: r.status == Reservation.CONFIRMED and r.check_in <= timezone.localdate()),
            ('Check-out', 'reservation_checkout', lambda r: r.status == Reservation.CHECKED_IN),
            ('Client absent', 'reservation_noshow',
             lambda r: r.status == Reservation.CONFIRMED and r.check_in < timezone.localdate()),
            ('Annuler', 'reservation_cancel',
             lambda r: r.status in (Reservation.PENDING, Reservation.CONFIRMED)),
        ])


@front_desk(roles=(ROLE_ADMIN,))
def reservation_delete(request, pk):
    return crud.delete_page(request, model=Reservation, pk=pk, success_url='reservation_list',
                            queryset=_reservations(request.user))


def _transition(request, pk, allowed, action, ok_msg):
    res = get_object_or_404(_reservations(request.user), pk=pk)
    if res.status not in allowed:
        messages.error(request, 'Action impossible dans l\'état actuel de la réservation.')
    else:
        action(res)
        messages.success(request, ok_msg)
    return redirect(safe_next(request, reverse('reservation_list')))


@front_desk
@require_POST
def reservation_confirm(request, pk):
    return _transition(request, pk, [Reservation.PENDING], services.confirm_reservation,
                       'Réservation confirmée, facture générée.')


@front_desk
@require_POST
def reservation_checkin(request, pk):
    res = get_object_or_404(_reservations(request.user), pk=pk)
    if res.check_in > timezone.localdate():
        messages.error(request, f'Check-in impossible avant la date d\'arrivée ({res.check_in:%d/%m/%Y}). '
                                'Modifiez la réservation si le client arrive plus tôt.')
        return redirect(safe_next(request, reverse('reservation_list')))
    return _transition(request, pk, [Reservation.CONFIRMED], services.check_in, 'Check-in effectué.')


@front_desk
@require_POST
def reservation_checkout(request, pk):
    unpaid = Invoice.objects.filter(reservation_id=pk, status=Invoice.UNPAID).first()
    msg = 'Check-out effectué : chambre envoyée au nettoyage.'
    if unpaid:
        msg += f' Attention : la facture #{unpaid.pk} ({unpaid.amount} TND) reste à encaisser.'
    return _transition(request, pk, [Reservation.CHECKED_IN], services.check_out, msg)


@front_desk
@require_POST
def reservation_cancel(request, pk):
    return _transition(request, pk, [Reservation.PENDING, Reservation.CONFIRMED],
                       services.cancel_reservation, 'Réservation annulée.')


@front_desk
@require_POST
def reservation_noshow(request, pk):
    """Le client n'est jamais arrivé : la chambre est libérée et la facture impayée retirée."""
    res = get_object_or_404(_reservations(request.user), pk=pk)
    if res.check_in >= timezone.localdate():
        messages.error(request, 'Attendez la fin du jour d\'arrivée avant de déclarer le client absent.')
        return redirect(safe_next(request, reverse('reservation_list')))
    return _transition(request, pk, [Reservation.CONFIRMED], services.mark_no_show,
                       'Client déclaré absent : la chambre est de nouveau libre.')


# ================================================================ RÉCEPTIONNISTE : réservations réclamées
@role_required(ROLE_RECEPTIONIST)
def claimed_list(request):
    """Demandes des clients de MON hôtel, en attente : le réceptionniste confirme ou refuse."""
    hotel = request.user.hotel
    claims = services.pending_claims(hotel.pk) if hotel else []
    page, page_query = crud.paginate(request, claims, 20)        # les plus anciennes d'abord
    return render(request, 'reception/claimed.html', {
        'hotel': hotel, 'claims': page.object_list, 'page': page, 'page_query': page_query,
        'total': len(claims)})


def _decide(request, pk, action, ok_msg):
    if not request.user.hotel_id:
        raise PermissionDenied
    res = get_object_or_404(_reservations(request.user), pk=pk)
    if not action(res):
        messages.error(request, 'Cette réservation a déjà été traitée.')
    else:
        messages.success(request, ok_msg)
    return redirect('claimed_list')


@role_required(ROLE_RECEPTIONIST)
@require_POST
def claimed_confirm(request, pk):
    return _decide(request, pk, services.confirm_claim, 'Réservation confirmée : le client est prévenu '
                                                       'et la facture est générée.')


@role_required(ROLE_RECEPTIONIST)
@require_POST
def claimed_refuse(request, pk):
    return _decide(request, pk, services.refuse_claim, 'Réservation refusée : le client est prévenu '
                                                      'et les chambres sont de nouveau libres.')


# ================================================================ RÉCEPTIONNISTE : factures
@front_desk
def invoice_list(request):
    qs = _invoices(request.user)
    st, hotel, q = request.GET.get('status'), request.GET.get('hotel'), (request.GET.get('q') or '').strip()
    if st:
        qs = qs.filter(status=st)
    if hotel:
        qs = qs.filter(reservation__room__hotel_id=hotel)
    if q:
        cond = name_query(q, 'reservation__client__') | Q(reservation__room__number__iexact=q)
        if q.lstrip('#').isdigit():
            cond |= Q(pk=int(q.lstrip('#'))) | Q(reservation_id=int(q.lstrip('#')))
        qs = qs.filter(cond)
    filters = [{'name': 'status', 'value': st, 'choices': Invoice.STATUS_CHOICES, 'label': 'Toutes'}]
    if len(hotel_choices(request.user)) > 1:
        filters.insert(0, {'name': 'hotel', 'value': hotel, 'choices': hotel_choices(request.user),
                           'label': 'Tous les hôtels'})
    return crud.list_page(
        request, title='Factures', queryset=qs, base_name='invoice', search=q,
        search_placeholder='Client, CIN, chambre ou n° de facture', filters=filters,
        columns=[('#', lambda i: i.pk), ('Client', lambda i: i.reservation.client.full_name),
                 ('Réservation', lambda i: f'#{i.reservation_id} – ch. {i.reservation.room.number}'),
                 ('Montant', lambda i: _money(i.amount)), ('Statut', lambda i: i.get_status_display()),
                 ('Paiement', lambda i: i.get_method_display() or '—'),
                 ('Émise le', lambda i: timezone.localtime(i.issued_at).strftime('%d/%m/%Y'))],
        links=[('Encaisser', 'invoice_pay', lambda i: i.status == Invoice.UNPAID),
               ('Imprimer', 'invoice_print', None)],
        edit_if=lambda i: i.status == Invoice.UNPAID, delete_if=lambda i: i.status == Invoice.UNPAID)


@front_desk
def invoice_add(request):
    return crud.form_page(request, form_class=InvoiceForm, title='Nouvelle facture',
                          form_kwargs={'user': request.user}, success_url='invoice_list')


def _unpaid_or_refuse(request, inv):
    if inv.status == Invoice.PAID:
        messages.error(request, f'La facture #{inv.pk} est payée : elle ne peut plus être modifiée ni supprimée.')
        return redirect('invoice_list')
    return None


@front_desk
def invoice_edit(request, pk):
    inv = get_object_or_404(_invoices(request.user), pk=pk)
    refused = _unpaid_or_refuse(request, inv)
    if refused:
        return refused
    return crud.form_page(request, form_class=InvoiceForm, title='Modifier la facture',
                          instance=inv,
                          form_kwargs={'user': request.user}, success_url='invoice_list')


@front_desk
def invoice_delete(request, pk):
    refused = _unpaid_or_refuse(request, get_object_or_404(_invoices(request.user), pk=pk))
    if refused:
        return refused
    return crud.delete_page(request, model=Invoice, pk=pk, success_url='invoice_list',
                            queryset=_invoices(request.user))


@front_desk
def invoice_pay(request, pk):
    """Encaissement : le réceptionniste choisit le mode de paiement (espèces, carte, virement)."""
    inv = get_object_or_404(_invoices(request.user), pk=pk)
    if inv.status == Invoice.PAID:
        messages.info(request, f'La facture #{inv.pk} est déjà payée.')
        return redirect('invoice_list')
    form = PaymentForm(request.POST or None, initial={'method': inv.method or 'cash'})
    if request.method == 'POST' and form.is_valid():
        services.pay_invoice(inv, form.cleaned_data['method'])
        messages.success(request, f'Facture #{inv.pk} payée ({inv.get_method_display()}).')
        return redirect(safe_next(request, reverse('invoice_list')))
    return render(request, 'reception/invoice_pay.html', {
        'invoice': inv, 'form': crud.bootstrapify(form), 'next': request.GET.get('next', '')})


# ================================================================ RÉCEPTIONNISTE : planifier un nettoyage
@front_desk
def cleaning_list(request):
    return crud.list_page(
        request, title='Planification des nettoyages', queryset=_cleaning(request.user), base_name='cleaning',
        columns=[('Chambre', lambda t: t.room.number),
                 ('Agent', lambda t: t.assigned_to.full_name if t.assigned_to else 'Tous'),
                 ('Heure prévue', lambda t: timezone.localtime(t.scheduled_for).strftime('%d/%m %H:%M')),
                 ('Statut', lambda t: t.get_status_display()), ('Note', lambda t: t.note or '—')])


@front_desk
def cleaning_add(request):
    def after_save(task):
        services.schedule_cleaning(task)   # prévient l'agent de la planification
        services.notify_due_cleaning()     # et, si l'heure est déjà passée, du rappel immédiat

    return crud.form_page(request, form_class=CleaningTaskForm, title='Planifier un nettoyage',
                          form_kwargs={'user': request.user}, success_url='cleaning_list', after_save=after_save)


@front_desk
def cleaning_edit(request, pk):
    return crud.form_page(request, form_class=CleaningTaskForm, title='Modifier le nettoyage',
                          instance=get_object_or_404(_cleaning(request.user), pk=pk),
                          form_kwargs={'user': request.user}, success_url='cleaning_list')


@front_desk
def cleaning_delete(request, pk):
    return crud.delete_page(request, model=CleaningTask, pk=pk, success_url='cleaning_list',
                            queryset=_cleaning(request.user))


# ================================================================ AGENT DE NETTOYAGE
def _task_columns():
    return [('Chambre', lambda t: t.room.number),
            ('Catégorie', lambda t: t.room.get_category_display()),
            ('Heure prévue', lambda t: timezone.localtime(t.scheduled_for).strftime('%d/%m %H:%M')),
            ('Statut', lambda t: ('En retard' if t.status == CleaningTask.PENDING
                                  and t.scheduled_for <= timezone.now() else t.get_status_display())),
            ('Note', lambda t: t.note or '—')]


@hotel_staff_required(ROLE_CLEANER)
def cleaner_todo(request):
    services.notify_due_cleaning()
    qs = CleaningTask.objects.for_cleaner(request.user).filter(
        status=CleaningTask.PENDING).select_related('room')
    return crud.list_page(
        request, title='Chambres à nettoyer', queryset=qs, columns=_task_columns(),
        extra_actions=[('Marquer comme nettoyée', 'cleaner_mark_done', None)])


@hotel_staff_required(ROLE_CLEANER)
def cleaner_done(request):
    qs = CleaningTask.objects.for_cleaner(request.user).filter(
        status=CleaningTask.DONE).select_related('room').order_by('-done_at')
    cols = _task_columns()[:2] + [
        ('Nettoyée le', lambda t: timezone.localtime(t.done_at).strftime('%d/%m %H:%M'))]
    return crud.list_page(request, title='Chambres déjà nettoyées', queryset=qs, columns=cols)


@hotel_staff_required(ROLE_CLEANER)
@require_POST
def cleaner_mark_done(request, pk):
    task = get_object_or_404(CleaningTask.objects.for_cleaner(request.user), pk=pk)
    if task.status == CleaningTask.PENDING:
        services.mark_cleaned(task)
        messages.success(request, f'Chambre {task.room.number} marquée comme nettoyée.')
    return redirect('cleaner_todo')


# ================================================================ CLIENT
@role_required(ROLE_CLIENT)
def client_reservations(request):
    qs = Reservation.objects.filter(client=request.user).select_related('room')
    return crud.list_page(
        request, title='Mes réservations', queryset=qs, add=False, edit=False, delete=False,
        columns=[('#', lambda r: r.pk), ('Chambre', lambda r: str(r.room)),
                 ('Arrivée', lambda r: r.check_in.strftime('%d/%m/%Y')),
                 ('Départ', lambda r: r.check_out.strftime('%d/%m/%Y')),
                 ('Total', lambda r: _money(r.total)), ('Statut', lambda r: r.get_status_display())],
        extra_actions=[('Annuler', 'client_cancel', _client_can_cancel)],
        subtitle='Annulation possible jusqu\'à la veille de l\'arrivée, tant que la facture n\'est pas payée')


@role_required(ROLE_CLIENT)
@require_POST
def client_cancel(request, pk):
    res = get_object_or_404(Reservation, pk=pk, client=request.user)
    if _client_can_cancel(res):
        services.cancel_reservation(res)
        messages.success(request, 'Réservation annulée.')
    else:
        messages.error(request, 'Cette réservation ne peut plus être annulée en ligne (séjour commencé ou '
                                'facture payée). Contactez la réception de l\'hôtel.')
    return redirect('client_reservations')


def _client_can_cancel(res):
    paid = Invoice.objects.filter(reservation=res, status=Invoice.PAID).exists()
    return (res.status in (Reservation.PENDING, Reservation.CONFIRMED)
            and res.check_in > timezone.localdate() and not paid)


@role_required(ROLE_CLIENT)
def client_invoices(request):
    qs = Invoice.objects.filter(reservation__client=request.user).select_related('reservation__room')
    return crud.list_page(
        request, title='Mes factures', queryset=qs, add=False, edit=False, delete=False,
        columns=[('#', lambda i: i.pk), ('Réservation', lambda i: f'#{i.reservation_id} – ch. {i.reservation.room.number}'),
                 ('Montant', lambda i: _money(i.amount)), ('Statut', lambda i: i.get_status_display()),
                 ('Paiement', lambda i: i.get_method_display() or '—')],
        links=[('Imprimer', 'invoice_print', None)])
