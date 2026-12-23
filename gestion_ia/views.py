"""Pages « Analyse IA » : une par rôle qui décide.

  super-administrateur : le groupe (prévisions de tous les hôtels, contrôles des hôtels à vérifier, emploi) ;
  propriétaire : ses hôtels (prévision, prix, chiffre d'affaires, ménage, arrivées à risque, recrutement du RH) ;
  RH : son équipe (besoin en personnel, avis sur les congés, meilleurs candidats, contrats qui se terminent).
"""
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from account.decorators import role_required
from account.models import ROLE_ADMIN, ROLE_HR
from gestion_hotel.forecast import available, forecast
from gestion_hotel.models import Hotel
from gestion_rh import recruitment as R
from gestion_rh.models import JobOffer, Leave

from . import advice as A
from . import insights as I
from .matching import rank_candidates, recommended_for


@login_required
def ai_home(request):
    user = request.user
    if user.is_superuser:
        return redirect('ai_group')
    if user.role == ROLE_ADMIN:
        return redirect('ai_owner')
    if user.role == ROLE_HR and user.hotel_id:
        return redirect('ai_hr')
    raise PermissionDenied


@login_required
def ai_group(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    today = timezone.localdate()
    rows = I.group_rows(Hotel.objects.public().order_by('name'), today)
    pending = [I.trust_checks(h) for h in Hotel.objects.filter(status__in=('pending', 'changes')).select_related('owner')]
    market = I.job_market(today)
    totals = {'week': I.weighted(rows, 'week'), 'month': I.weighted(rows, 'month'),
              'revenue': sum((r['revenue']['total'] for r in rows), 0),
              'booked': sum((r['revenue']['booked'] for r in rows), 0),
              'gap_hotels': sum(1 for r in rows if r['gap']),
              'seekers': sum(r['seekers'] for r in market['rows']),
              'positions': sum(r['positions'] for r in market['rows'])}
    decisions = _group_decisions(rows, pending, market)
    return render(request, 'ia/group.html', {'rows': rows, 'pending': pending, 'market': market, 'totals': totals,
                                             'decisions': decisions, 'ml_ready': available(), 'today': today})


def _n(n, word, plural=None):
    return f'{n} {word if n == 1 else plural or word + "s"}'


def _group_decisions(rows, pending, market):
    """Les quelques décisions à prendre : les plus graves d'abord, puis les plus grandes à gravité égale."""
    out = []

    def add(level, weight, icon, url, text):
        out.append({'level': level, 'weight': weight, 'icon': icon, 'url': url, 'text': text})
    for p in pending:
        weak = [c['label'].lower() for c in p['checks'] if not c['ok']]
        add(p['level'], 100, 'bi-patch-check', ('review_detail', p['hotel'].pk),
            f'Vérifier « {p["hotel"].name} » : contrôles à {p["score"]} %'
            + (f' (à regarder : {", ".join(weak[:3])})' if weak else ''))
    for r in rows:
        url = ('ai_owner_hotel', r['hotel'].pk)
        if r['gap']:
            add('bad' if r['gap'] >= 5 else 'warn', r['gap'], 'bi-people', url,
                f'{r["hotel"].name} : il manquera jusqu\'à {_n(r["gap"], "agent")} de ménage '
                f'le {r["staffing"]["peak"]["date"]:%d/%m}')
        if r['signal'] == 'high':
            add('ok', r['high_nights'], 'bi-graph-up-arrow', url,
                f'{r["hotel"].name} : {_n(r["high_nights"], "nuit")} au-dessus de {I.HIGH} % : les prix peuvent monter')
        elif r['signal'] == 'low':
            add('warn', r['low_nights'] / 3, 'bi-graph-down-arrow', url,
                f'{r["hotel"].name} : {_n(r["low_nights"], "nuit")} sous {I.LOW} % : une promotion aiderait')
    for h in market['offers']:
        if h['best'] < 55:
            add('warn', 3, 'bi-briefcase', None, f'Offre difficile à pourvoir : « {h["offer"].title} » '
                f'({h["offer"].hotel.name}), meilleur candidat à {h["best"]} %')
    order = {'bad': 0, 'warn': 1, 'ok': 2}
    return sorted(out, key=lambda d: (order[d['level']], -d['weight']))[:10]


@role_required(ROLE_ADMIN)
def ai_owner(request, pk=None):
    user, today = request.user, timezone.localdate()
    hotels = list(user.managed_hotels().public().order_by('name'))
    if not hotels:
        return render(request, 'ia/owner.html', {'hotels': [], 'ml_ready': available()})
    hotel = get_object_or_404(user.managed_hotels().public(), pk=pk) if pk else hotels[0]
    rows = I.group_rows(hotels, today)
    detail = next((r for r in rows if r['hotel'].pk == hotel.pk), None)
    rh = hotel.staff.filter(role=ROLE_HR, is_active=True).first()
    rh_offer = JobOffer.objects.visible().filter(hotel=hotel, role=ROLE_HR).first()
    rh_candidates = []
    if not rh:
        target = rh_offer or JobOffer(hotel=hotel, role=ROLE_HR, title='Responsable des ressources humaines',
                                      description='Gestion du personnel, contrats, paie, congés et recrutement.')
        rh_candidates = rank_candidates(target, R.job_seekers().filter(role=ROLE_HR), today)[:4]
    risky = I.risky_arrivals([hotel], today, limit=8)
    return render(request, 'ia/owner.html', {
        'hotels': hotels, 'hotel': hotel, 'd': detail, 'forecast': detail['fc'] if detail else None,
        'risky': risky, 'rh': rh, 'todo': A.owner_todo(hotel, detail, risky, rh, rh_candidates),
        'week_sentence': A.week_sentence(detail['fc']) if detail else '', 'compare': A.hotel_word_rows(rows),
        'ml_ready': available(), 'per_cleaner': I.ROOMS_PER_CLEANER, 'today': today})


@role_required(ROLE_HR, ROLE_ADMIN)
def ai_hr(request, pk=None):
    user, today = request.user, timezone.localdate()
    if user.role == ROLE_HR:
        if not user.hotel_id:
            raise PermissionDenied
        hotel = user.hotel
    else:
        hotels = user.managed_hotels().public().order_by('name')
        hotel = get_object_or_404(hotels, pk=pk) if pk else hotels.first()
        if hotel is None:
            return redirect('ai_owner')
    fc60 = forecast(hotel, days=60, today=today)
    staff = I.staffing(hotel, fc60) if fc60 else None
    pending = (Leave.objects.filter(user__hotel=hotel, status=Leave.PENDING).select_related('user')
               .order_by('start'))
    offers = []
    for o in JobOffer.objects.visible().filter(hotel=hotel).order_by('start_date'):
        apps = list(o.applications.filter(status__in=('applied', 'shortlisted', 'interview'))
                    .select_related('candidate'))
        by_user = {a.candidate_id: a for a in apps}
        people = ([{'user': u, 'm': m, 'app': by_user[u.pk]} for u, m in rank_candidates(o, [a.candidate for a in apps], today)]
                  + [{'user': u, 'm': m, 'app': None} for u, m in recommended_for(o, 4, today)])
        people.sort(key=lambda p: -p['m'].score)
        offers.append({'offer': o, 'people': people[:5], 'n_apps': len(apps),
                       'n_new': sum(1 for a in apps if a.status == 'applied')})
    leaves = I.leave_advice(hotel, pending, fc60)
    ending = I.contracts_ending(hotel, fc60, today)
    here = reverse('ai_hr') if user.role == ROLE_HR else reverse('ai_hr_hotel', args=[hotel.pk])
    hotels = list(user.managed_hotels().public().order_by('name')) if user.role == ROLE_ADMIN else []
    return render(request, 'ia/hr.html', {
        'hotel': hotel, 'hotels': hotels, 'fc': fc60, 'staff': staff, 'offers': offers, 'ml_ready': available(),
        'todo': A.hr_todo(hotel, staff, leaves, ending, offers, here),
        'week_sentence': A.week_sentence(fc60) if fc60 else '', 'staff_sentence': A.staff_sentence(staff),
        'per_cleaner': I.ROOMS_PER_CLEANER, 'today': today})


@login_required
def ai_models(request):
    user = request.user
    if not (user.is_superuser or user.role == ROLE_ADMIN or (user.role == ROLE_HR and user.hotel_id)):
        raise PermissionDenied
    return render(request, 'ia/models.html', {'card': I.model_card(), 'ml_ready': available()})
