"""Espace RH : équipe, fiche employé, paie du mois, congés ; et « Mon espace » pour chaque employé.

Périmètre : un RH gère le personnel d'exploitation (réception, cuisine, ménage) de SON hôtel ;
un administrateur gère tout le personnel (RH compris) des hôtels qu'il dirige.
"""
from datetime import date, timedelta
from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from account.crud import bootstrapify, paginate
from account.models import ROLE_ADMIN, ROLE_HR, STAFF_ROLES, Notification, active_hr, hr_taken_message
from gestion_rooms.views import name_query, safe_next

from .forms import ContractForm, EmployeeAccountForm, LeaveForm, MyLeaveForm, PayForm, PayslipForm
from .models import Contract, Leave, Payslip, month_end, month_start, next_months, on_leave_ids

User = get_user_model()


def hr_required(view):
    """RH (rattaché à un hôtel) ou administrateur."""
    @wraps(view)
    @login_required
    def inner(request, *args, **kwargs):
        if request.user.role not in (ROLE_HR, ROLE_ADMIN):
            raise PermissionDenied
        if request.user.role == ROLE_HR and not request.user.hotel_id:
            return render(request, 'account/no_hotel.html', status=403)
        return view(request, *args, **kwargs)
    return inner


def staff_required(view):
    """Tout employé d'un hôtel (RH, réception, cuisine, ménage) : son propre espace."""
    @wraps(view)
    @login_required
    def inner(request, *args, **kwargs):
        if request.user.role not in STAFF_ROLES:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return inner


def employees(user):
    """Les employés que cet utilisateur gère (jamais lui-même)."""
    return (User.objects.filter(hotel__in=user.hr_hotels(), role__in=user.manageable_roles())
            .exclude(pk=user.pk).select_related('hotel', 'contract'))


def _employee(request, pk):
    return get_object_or_404(employees(request.user), pk=pk)


def _notify(users, message):
    Notification.objects.bulk_create([Notification(user=u, message=message) for u in users if u])


def _hr_people(hotel_id, requester=None):
    """Qui doit être prévenu d'une demande de congé : le RH de l'hôtel, sinon son propriétaire.
    Un RH qui demande un congé ne se l'envoie pas à lui-même : c'est le propriétaire qui décide."""
    rh = list(User.objects.filter(role=ROLE_HR, hotel_id=hotel_id, is_active=True)
              .exclude(pk=getattr(requester, 'pk', None)))
    if rh and getattr(requester, 'role', None) != ROLE_HR:
        return rh
    from gestion_hotel.models import Hotel
    hotel = Hotel.objects.filter(pk=hotel_id).select_related('owner').first()
    return [hotel.owner] if hotel else []


def _hotel_filter(request):
    hotels = list(request.user.hr_hotels().order_by('name'))
    chosen = request.GET.get('hotel') or request.POST.get('hotel') or ''
    return hotels, chosen if chosen.isdigit() else ''


def _month(raw):
    try:
        y, m = (int(x) for x in (raw or '').split('-')[:2])
        return date(y, m, 1)
    except (TypeError, ValueError):
        return month_start(timezone.localdate())


# ================================================================ équipe
@hr_required
def team(request):
    today = timezone.localdate()
    hotels, hotel = _hotel_filter(request)
    qs = employees(request.user).order_by('nom', 'prenom')
    q, role, state = (request.GET.get('q') or '').strip(), request.GET.get('role', ''), request.GET.get('state', '')
    if hotel:
        qs = qs.filter(hotel_id=hotel)
    if q:
        qs = qs.filter(name_query(q) | Q(contract__position__icontains=q))
    if role:
        qs = qs.filter(role=role)
    away = set(on_leave_ids(today))
    if state == 'active':
        qs = qs.filter(is_active=True)
    elif state == 'inactive':
        qs = qs.filter(is_active=False)
    elif state == 'leave':
        qs = qs.filter(pk__in=away)
    elif state == 'nocontract':
        qs = qs.filter(contract__isnull=True, is_active=True)
    page, page_query = paginate(request, qs, 30)
    everyone = employees(request.user).filter(**({'hotel_id': hotel} if hotel else {}))
    soon = Contract.objects.filter(user__in=everyone.filter(is_active=True), end_date__isnull=False,
                                   end_date__gte=today, end_date__lte=today + timedelta(days=30))
    leaves_by_user = {lv.user_id: lv for lv in Leave.objects.on(today).filter(user__in=everyone)}
    return render(request, 'rh/team.html', {
        'page': page, 'page_query': page_query, 'q': q, 'role': role, 'state': state,
        'hotels': hotels, 'hotel': hotel, 'away': away, 'leaves_by_user': leaves_by_user,
        'roles': [(r, label) for r, label in User._meta.get_field('role').choices
                  if r in request.user.manageable_roles()],
        'counts': {'active': everyone.filter(is_active=True).count(),
                   'leave': everyone.filter(pk__in=away).count(),
                   'pending': Leave.objects.filter(user__in=everyone, status=Leave.PENDING).count(),
                   'nocontract': everyone.filter(contract__isnull=True, is_active=True).count(),
                   'ending': soon.count()},
    })


def _employee_forms(request, user=None):
    contract = getattr(user, 'contract', None) if user else None
    account = EmployeeAccountForm(request.POST or None, instance=user, manager=request.user, prefix='acc')
    contract_form = ContractForm(request.POST or None, instance=contract, prefix='ctr')
    return account, contract_form


@hr_required
def employee_add(request):
    account, contract = _employee_forms(request)
    if request.method == 'POST' and account.is_valid() and contract.is_valid():
        with transaction.atomic():
            user = account.save()
            c = contract.save(commit=False)
            c.user = user
            c.save()
            if user.role == ROLE_HR:
                from .recruitment import close_hr_post
                close_hr_post(user.hotel)
        messages.success(request, f'{user.full_name} a rejoint l\'équipe. Transmettez-lui son e-mail et son '
                                  'mot de passe provisoire.')
        return redirect('rh_employee', pk=user.pk)
    return render(request, 'rh/employee_form.html', {
        'account': bootstrapify(account), 'contract': bootstrapify(contract), 'title': 'Nouvel employé'})


@hr_required
def employee_edit(request, pk):
    user = _employee(request, pk)
    account, contract = _employee_forms(request, user)
    if request.method == 'POST' and account.is_valid() and contract.is_valid():
        with transaction.atomic():
            account.save()
            c = contract.save(commit=False)
            c.user = user
            c.save()
            if user.role == ROLE_HR and user.is_active:
                from .recruitment import close_hr_post
                close_hr_post(user.hotel)
        messages.success(request, 'Fiche enregistrée.')
        return redirect('rh_employee', pk=user.pk)
    return render(request, 'rh/employee_form.html', {
        'account': bootstrapify(account), 'contract': bootstrapify(contract),
        'title': f'Modifier · {user.full_name}', 'employee': user})


@hr_required
def employee_detail(request, pk):
    user = _employee(request, pk)
    contract = getattr(user, 'contract', None)
    today = timezone.localdate()
    return render(request, 'rh/employee_detail.html', {
        'emp': user, 'contract': contract, 'today': today,
        'on_leave': Leave.objects.on(today).filter(user=user).first(),
        'leaves': user.leaves.all()[:12], 'payslips': user.payslips.select_related('hotel')[:12],
        'leave_used': contract.leave_used() if contract else 0,
        'leave_left': contract.leave_left() if contract else None,
    })


@hr_required
@require_POST
def employee_release(request, pk):
    """Fin de contrat : l'employé quitte l'hôtel et redevient demandeur d'emploi. Sa paie est conservée."""
    from .recruitment import release
    user = _employee(request, pk)
    release(user, (request.POST.get('reason') or '').strip())
    messages.success(request, f'{user.full_name} a quitté l\'équipe ; son profil est de nouveau visible des recruteurs.')
    return redirect('rh_team')


@hr_required
@require_POST
def employee_toggle(request, pk):
    """Départ d'un employé : son compte est désactivé (jamais supprimé, la paie est conservée)."""
    user = _employee(request, pk)
    other = active_hr(user.hotel_id, exclude_pk=user.pk) if user.role == ROLE_HR and not user.is_active else None
    if other:
        messages.error(request, hr_taken_message(user.hotel, other) + ' Mettez d\'abord fin à son poste.')
        return redirect('rh_employee', pk=user.pk)
    user.is_active = not user.is_active
    user.save(update_fields=['is_active'])
    messages.success(request, f'{user.full_name} : compte {"réactivé" if user.is_active else "désactivé"}.')
    return redirect('rh_employee', pk=user.pk)


# ================================================================ paie
@hr_required
def payroll(request):
    month = _month(request.GET.get('month'))
    hotels, hotel = _hotel_filter(request)
    staff = employees(request.user).order_by('nom', 'prenom')
    if hotel:
        staff = staff.filter(hotel_id=hotel)
    slips = {p.user_id: p for p in Payslip.objects.filter(month=month, user__in=staff)}
    rows, totals = [], {'gross': Decimal(0), 'cnss': Decimal(0), 'net': Decimal(0), 'paid': Decimal(0)}
    for emp in staff:
        slip = slips.get(emp.pk)
        contract = getattr(emp, 'contract', None)
        if slip is None and (not emp.is_active or contract is None):
            continue
        if slip is None and (contract.start_date > month_end(month)
                             or (contract.end_date and contract.end_date < month)):
            continue
        rows.append({'emp': emp, 'slip': slip, 'contract': contract})
        if slip:
            totals['gross'] += slip.gross
            totals['cnss'] += slip.cnss
            totals['net'] += slip.net
            if slip.status == Payslip.PAID:
                totals['paid'] += slip.net
    page, page_query = paginate(request, rows, 40)
    return render(request, 'rh/payroll.html', {
        'month': month, 'months': next_months(12), 'rows': page.object_list, 'page': page,
        'page_query': page_query, 'totals': totals, 'hotels': hotels, 'hotel': hotel,
        'missing': sum(1 for r in rows if r['slip'] is None),
        'drafts': sum(1 for r in rows if r['slip'] and r['slip'].status == Payslip.DRAFT),
        'pay_form': PayForm(), 'is_current': month == month_start(timezone.localdate()),
    })


@hr_required
@require_POST
def payroll_generate(request):
    """Prépare les fiches du mois (brouillons) pour chaque employé actif sous contrat, au prorata
    des jours travaillés s'il est arrivé ou parti pendant le mois."""
    month = _month(request.POST.get('month'))
    hotels, hotel = _hotel_filter(request)
    staff = employees(request.user).filter(is_active=True, contract__isnull=False)
    if hotel:
        staff = staff.filter(hotel_id=hotel)
    made = 0
    for emp in staff:
        c = emp.contract
        if c.start_date > month_end(month) or (c.end_date and c.end_date < month) or not emp.hotel_id:
            continue
        try:
            with transaction.atomic():
                Payslip.objects.create(user=emp, hotel_id=emp.hotel_id, month=month,
                                       base_salary=c.salary_for(month))
            made += 1
        except IntegrityError:            # déjà préparée
            continue
    messages.success(request, f'{made} fiche{"s" if made > 1 else ""} de paie préparée{"s" if made > 1 else ""} '
                              f'pour {month:%m/%Y}.' if made else 'Toutes les fiches de ce mois existent déjà.')
    return redirect(f'{reverse("rh_payroll")}?month={month:%Y-%m}' + (f'&hotel={hotel}' if hotel else ''))


def _my_slip(request, pk):
    return get_object_or_404(Payslip.objects.select_related('user', 'hotel'), pk=pk,
                             user__in=employees(request.user))


@hr_required
def payslip_edit(request, pk):
    slip = _my_slip(request, pk)
    back = f'{reverse("rh_payroll")}?month={slip.month:%Y-%m}'
    if slip.status == Payslip.PAID:
        messages.error(request, 'Une fiche déjà payée ne se modifie plus.')
        return redirect(back)
    form = PayslipForm(request.POST or None, instance=slip)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Fiche de {slip.user.full_name} enregistrée : net {slip.net} TND.')
        return redirect(back)
    return render(request, 'rh/payslip_form.html', {'form': bootstrapify(form), 'slip': slip, 'back': back})


@hr_required
@require_POST
def payslip_pay(request, pk):
    slip = _my_slip(request, pk)
    form = PayForm(request.POST)
    if slip.status == Payslip.DRAFT and form.is_valid():
        slip.status, slip.method = Payslip.PAID, form.cleaned_data['method']
        slip.save()
        _notify([slip.user], f'Votre salaire de {slip.month:%m/%Y} a été versé : {slip.net} TND.')
        messages.success(request, f'Salaire de {slip.user.full_name} marqué comme payé.')
    return redirect(safe_next(request, f'{reverse("rh_payroll")}?month={slip.month:%Y-%m}'))


@hr_required
@require_POST
def payroll_pay_all(request):
    month = _month(request.POST.get('month'))
    hotels, hotel = _hotel_filter(request)
    form = PayForm(request.POST)
    drafts = Payslip.objects.filter(month=month, status=Payslip.DRAFT, user__in=employees(request.user))
    if hotel:
        drafts = drafts.filter(hotel_id=hotel)
    n = 0
    if form.is_valid():
        for slip in drafts.select_related('user'):
            slip.status, slip.method = Payslip.PAID, form.cleaned_data['method']
            slip.save()
            _notify([slip.user], f'Votre salaire de {slip.month:%m/%Y} a été versé : {slip.net} TND.')
            n += 1
    messages.success(request, f'{n} salaire{"s" if n > 1 else ""} marqué{"s" if n > 1 else ""} comme payé{"s" if n > 1 else ""}.')
    return redirect(f'{reverse("rh_payroll")}?month={month:%Y-%m}' + (f'&hotel={hotel}' if hotel else ''))


@login_required
def payslip_print(request, pk):
    """Fiche de paie imprimable : pour le RH / l'admin concerné, ou pour l'employé lui-même."""
    slip = get_object_or_404(Payslip.objects.select_related('user', 'hotel', 'user__contract'), pk=pk)
    # l'employé lui-même, ou le RH / propriétaire de l'hôtel qui a payé (même si l'employé est parti depuis)
    if slip.user_id != request.user.pk and not request.user.hr_hotels().filter(pk=slip.hotel_id).exists():
        raise Http404
    return render(request, 'rh/payslip_print.html', {'slip': slip})


# ================================================================ congés
@hr_required
def leaves(request):
    today = timezone.localdate()
    tab = request.GET.get('tab') or 'pending'
    people = employees(request.user)
    qs = Leave.objects.filter(user__in=people).select_related('user', 'user__hotel')
    lists = {'pending': qs.filter(status=Leave.PENDING).order_by('start'),
             'current': qs.filter(status=Leave.APPROVED, end__gte=today).order_by('start'),
             'past': qs.exclude(status=Leave.PENDING).filter(Q(end__lt=today) | ~Q(status=Leave.APPROVED))
             .order_by('-start')}
    if tab not in lists:
        tab = 'pending'
    form = LeaveForm(request.POST or None, employees=people)
    if request.method == 'POST' and form.is_valid():
        lv = form.save(commit=False)
        lv.status, lv.decided_by, lv.decided_at = Leave.APPROVED, request.user, timezone.now()
        lv.save()
        _notify([lv.user], f'Absence enregistrée par le RH : {lv.get_kind_display().lower()} du '
                           f'{lv.start:%d/%m} au {lv.end:%d/%m}.')
        messages.success(request, f'Absence de {lv.user.full_name} enregistrée.')
        return redirect(f'{reverse("rh_leaves")}?tab=current')
    page, page_query = paginate(request, lists[tab], 30)
    return render(request, 'rh/leaves.html', {
        'tab': tab, 'page': page, 'page_query': page_query, 'form': bootstrapify(form), 'today': today,
        'counts': {k: v.count() for k, v in lists.items()}})


@hr_required
@require_POST
def leave_decide(request, pk, decision):
    if decision not in ('approve', 'refuse'):
        raise Http404
    lv = get_object_or_404(Leave.objects.select_related('user'), pk=pk, user__in=employees(request.user))
    if lv.status != Leave.PENDING:
        messages.error(request, 'Cette demande a déjà été traitée.')
    else:
        lv.status = Leave.APPROVED if decision == 'approve' else Leave.REFUSED
        lv.decided_by, lv.decided_at = request.user, timezone.now()
        lv.save(update_fields=['status', 'decided_by', 'decided_at'])
        word = 'acceptée' if lv.status == Leave.APPROVED else 'refusée'
        _notify([lv.user], f'Votre demande de {lv.get_kind_display().lower()} du {lv.start:%d/%m} au '
                           f'{lv.end:%d/%m} a été {word}.')
        messages.success(request, f'Demande de {lv.user.full_name} {word}.')
    return redirect(safe_next(request, reverse('rh_leaves')))


# ================================================================ mon espace (chaque employé)
@staff_required
def my_space(request):
    user = request.user
    if not user.hotel_id:                       # sans emploi : la recherche d'emploi tient lieu d'espace
        return redirect('dashboard')
    contract = getattr(user, 'contract', None)
    form = MyLeaveForm(request.POST or None, instance=Leave(user=user))
    if request.method == 'POST' and form.is_valid():
        lv = form.save()
        _notify(_hr_people(user.hotel_id, user), f'Demande de congé de {user.full_name} : {lv.get_kind_display().lower()} '
                                           f'du {lv.start:%d/%m} au {lv.end:%d/%m}.')
        messages.success(request, 'Demande envoyée au RH. Vous serez prévenu de sa réponse.')
        return redirect('rh_my_space')
    return render(request, 'rh/my_space.html', {
        'contract': contract, 'form': bootstrapify(form), 'leaves': user.leaves.all()[:12],
        'payslips': user.payslips.filter(status=Payslip.PAID)[:12],
        'leave_used': contract.leave_used() if contract else 0,
        'leave_left': contract.leave_left() if contract else None})


@staff_required
@require_POST
def my_leave_cancel(request, pk):
    lv = get_object_or_404(Leave, pk=pk, user=request.user, status=Leave.PENDING)
    lv.status = Leave.CANCELLED
    lv.save(update_fields=['status'])
    messages.success(request, 'Demande annulée.')
    return redirect('rh_my_space')


def hr_summary(user):
    """Chiffres du tableau de bord RH (et de la ligne « Personnel » de l'admin)."""
    today = timezone.localdate()
    people = employees(user)
    month = month_start(today)
    slips = Payslip.objects.filter(month=month, user__in=people)
    payroll_total = sum((s.net for s in slips), Decimal(0))
    return {
        'active': people.filter(is_active=True).count(),
        'away': list(Leave.objects.on(today).filter(user__in=people).select_related('user')[:8]),
        'pending': list(Leave.objects.filter(user__in=people, status=Leave.PENDING).select_related('user')
                        .order_by('start')[:8]),
        'ending': list(Contract.objects.filter(user__in=people.filter(is_active=True), end_date__gte=today,
                                               end_date__lte=today + timedelta(days=30))
                       .select_related('user').order_by('end_date')[:6]),
        'nocontract': people.filter(is_active=True, contract__isnull=True).count(),
        'month': month, 'payroll_total': payroll_total,
        'slips_missing': max(people.filter(is_active=True, contract__isnull=False).count() - slips.count(), 0),
        'slips_unpaid': slips.filter(status=Payslip.DRAFT).count(),
        'payroll_paid': slips.filter(status=Payslip.PAID).aggregate(t=Sum('base_salary'))['t'] or 0,
    }
