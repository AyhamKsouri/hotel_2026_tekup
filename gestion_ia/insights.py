"""Analyses et conseils tirés de la prévision d'occupation (gestion_hotel/forecast.py) et des données de l'hôtel.

Chaque conseil dit d'où il vient : la prévision vient d'un modèle appris (XGBoost) ; les recommandations qui en
découlent (prix, effectif, congés, risque d'absence) sont des règles simples et réglables, écrites ci-dessous.
"""
import math
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone

from gestion_hotel.forecast import forecast

ROOMS_PER_CLEANER = 15        # chambres entretenues par agent et par jour (norme courante : 13 à 16)
WORK_SHARE = 6 / 7            # un jour de repos par semaine : 6 agents sur 7 travaillent un jour donné
HIGH, LOW = 90, 45            # taux prévus (%) au-dessus / au-dessous desquels on parle de forte / faible demande
BUSY = 80                     # au-delà, une absence pèse sur une équipe
RISK_HIGH, RISK_MEDIUM = 55, 35    # un seul signal ne suffit pas, sauf une absence sans prévenir


def plural(n, one, many):
    return f'{n} {one if n == 1 else many}'


# ------------------------------------------------------------------ prévision et prix
def demand_periods(nights):
    """Nuits consécutives de forte ou de faible demande, avec le conseil de prix correspondant."""
    periods, cur = [], None
    for n in nights:
        kind = 'high' if n['rate'] >= HIGH else 'low' if n['rate'] <= LOW else None
        if cur and kind == cur['kind'] and (n['date'] - cur['end']).days == 1:
            cur['end'] = n['date']
            cur['rates'].append(n['rate'])
            continue
        if cur:
            periods.append(cur)
        cur = {'kind': kind, 'start': n['date'], 'end': n['date'], 'rates': [n['rate']]} if kind else None
    if cur:
        periods.append(cur)
    for p in periods:
        p['nights'] = (p['end'] - p['start']).days + 1
        p['rate'] = round(sum(p['rates']) / len(p['rates']))
        if p['kind'] == 'high':
            p['title'] = 'Forte demande'
            p['advice'] = 'Augmenter les prix de 10 à 15 % et ne plus accorder de remise sur ces nuits.'
        else:
            p['title'] = 'Demande faible'
            p['advice'] = 'Lancer une promotion (−15 %) ou une offre ciblée pour remplir ces nuits.'
    return periods


def _room_prices(hotel):
    prices = list(hotel.rooms.values_list('price_per_night', flat=True))
    return (sum(prices, Decimal(0)) / len(prices)) if prices else Decimal(0)


def revenue(hotel, fc):
    """Hébergement des nuits prévues : déjà réservé (prix réels) et attendu en plus (prix moyen des chambres)."""
    from gestion_rooms.models import Reservation
    nights = [n['date'] for n in fc['nights']]
    first, last = nights[0], nights[-1]
    booked = Decimal(0)
    for r in (Reservation.objects.active().filter(room__hotel=hotel, check_in__lte=last, check_out__gt=first)
              .select_related('room')):
        per_night = (r.price_override / r.nights) if r.price_override and r.nights else r.room.price_per_night
        inside = (min(r.check_out, last + timedelta(days=1)) - max(r.check_in, first)).days
        booked += per_night * max(inside, 0)
    extra = _room_prices(hotel) * sum(n['extra'] for n in fc['nights'])
    return {'booked': booked.quantize(Decimal(1)), 'extra': extra.quantize(Decimal(1)),
            'total': (booked + extra).quantize(Decimal(1))}


# ------------------------------------------------------------------ personnel
def _team(hotel, role):
    return list(hotel.staff.filter(role=role, is_active=True))


def _absent(members, day, extra=None):
    from gestion_rh.models import Leave
    ids = set(Leave.objects.on(day).filter(user__in=members).values_list('user_id', flat=True))
    if extra is not None:
        ids.add(extra)
    return len(ids)


def cleaners_needed(occupied):
    return math.ceil(occupied / ROOMS_PER_CLEANER / WORK_SHARE) if occupied else 0


def staffing(hotel, fc, days=14):
    """Agents de ménage nécessaires chaque jour (chambres occupées prévues ÷ 15, repos compris) et présents."""
    team = _team(hotel, 'cleaner')
    rows = []
    for n in fc['nights'][:days]:
        need = cleaners_needed(n['forecast'])
        present = len(team) - _absent(team, n['date'])
        rows.append({'date': n['date'], 'rate': n['rate'], 'rooms': n['forecast'], 'need': need,
                     'present': present, 'gap': max(0, need - present)})
    peak = max(rows, key=lambda r: (r['gap'], r['need'])) if rows else None
    scale = max([len(team), 1] + [r['need'] for r in rows])          # une seule échelle pour le graphique
    return {'team': len(team), 'days': rows, 'peak': peak, 'scale': scale,
            'gap_days': sum(1 for r in rows if r['gap'])}


ROLE_WORDS = {'cleaner': ('agent de ménage', 'agents de ménage'), 'receptionist': ('réceptionniste', 'réceptionnistes'),
              'chef': ('cuisinier', 'cuisiniers'), 'rh': ('RH', 'RH')}


def role_word(role, n):
    one, many = ROLE_WORDS.get(role, ('employé', 'employés'))
    return plural(n, one, many)


def day_text(d):
    from django.utils.formats import date_format
    return date_format(d, 'l j F')


def leave_advice(hotel, leaves, fc60):
    """Avis en mots simples sur chaque congé à valider : l'équipe restante suffira-t-elle les jours du congé ?"""
    by_date = {n['date']: n for n in (fc60['nights'] if fc60 else [])}
    verdicts = {'ok': 'Vous pouvez accepter', 'warn': 'À réfléchir', 'bad': 'Déconseillé', 'unknown': 'À vous de voir'}
    out = []
    for lv in leaves:
        role = lv.user.role
        team = _team(hotel, role)
        days = [lv.start + timedelta(days=i) for i in range((lv.end - lv.start).days + 1)]
        known = [d for d in days if d in by_date]
        if not known:
            out.append({'leave': lv, 'level': 'unknown', 'verdict': verdicts['unknown'], 'rate': None,
                        'text': 'C\'est dans plus de deux mois, trop tôt pour savoir si l\'hôtel sera plein. '
                                'Décidez selon votre planning.'})
            continue
        worst = None
        for d in known:
            n = by_date[d]
            absent = _absent(team, d, extra=lv.user_id)
            left = len(team) - absent
            if role == 'cleaner':
                need = cleaners_needed(n['forecast'])
                level = 'bad' if left < need else 'warn' if n['rate'] >= BUSY and left - need <= 1 else 'ok'
                text = {'bad': f'Le {day_text(d)}, il ne resterait que {role_word(role, left)} alors qu\'il en faut {need}.',
                        'warn': f'L\'hôtel sera bien rempli : il resterait {role_word(role, left)} pour {need} nécessaires '
                                f'le {day_text(d)}.',
                        'ok': f'Il restera assez d\'agents de ménage : {left} pour {need} nécessaires.'}[level]
            else:
                share = absent / len(team) if team else 1
                level = 'bad' if left <= 0 else 'warn' if n['rate'] >= BUSY and share > .34 else 'ok'
                text = {'bad': f'Le {day_text(d)}, il n\'y aurait plus aucun {ROLE_WORDS.get(role, ("employé",))[0]}.',
                        'warn': f'Le {day_text(d)}, {absent} {ROLE_WORDS.get(role, ("", "employés"))[1]} sur {len(team)} '
                                f'seraient absents alors que l\'hôtel sera bien rempli.',
                        'ok': f'{role_word(role, left)} sur {len(team)} resteront présents.'}[level]
            rank = {'ok': 0, 'warn': 1, 'bad': 2}[level]
            if worst is None or (rank, n['rate']) > (worst[0], worst[1]):
                worst = (rank, n['rate'], level, text)
        peak = max(by_date[d]['rate'] for d in known)
        out.append({'leave': lv, 'level': worst[2], 'verdict': verdicts[worst[2]], 'rate': peak, 'text': worst[3]})
    return out


def contracts_ending(hotel, fc60, today, days=45):
    from gestion_rh.models import Contract
    by_date = {n['date']: n['rate'] for n in (fc60['nights'] if fc60 else [])}
    out = []
    for c in (Contract.objects.filter(user__hotel=hotel, user__is_active=True, end_date__gte=today,
                                      end_date__lte=today + timedelta(days=days)).select_related('user')):
        after = [r for d, r in by_date.items() if d > c.end_date][:14]
        rate = round(sum(after) / len(after)) if after else None
        advice = ('Renouveler : l\'activité reste forte après cette date' if rate and rate >= BUSY else
                  'Pas de besoin particulier après cette date' if rate is not None else 'À décider')
        out.append({'contract': c, 'rate': rate, 'advice': advice})
    return out


# ------------------------------------------------------------------ arrivées à risque
def risky_arrivals(hotels, today=None, days=7, limit=12):
    """Arrivées des 7 prochains jours au risque d'absence ou d'annulation, d'après l'historique du client.
    Règles tirées de l'étude (ml/NOTES.md, étape 6) : les annulations passées du client sont le meilleur signal,
    puis le délai entre réservation et arrivée. Ce n'est pas un modèle entraîné sur nos données."""
    from gestion_rooms.models import Reservation
    today = today or timezone.localdate()
    upcoming = list(Reservation.objects.filter(room__hotel__in=hotels, status__in=(Reservation.PENDING,
                    Reservation.CONFIRMED), check_in__gte=today, check_in__lte=today + timedelta(days=days))
                    .select_related('client', 'room__hotel'))
    history = Counter()
    for client_id, status in (Reservation.objects.filter(client__in={r.client_id for r in upcoming},
                              check_in__lt=today).values_list('client_id', 'status')):
        history[(client_id, status)] += 1
    out = []
    for r in upcoming:
        score, why = 10, []
        no_show = history[(r.client_id, Reservation.NO_SHOW)]
        cancelled = history[(r.client_id, Reservation.CANCELLED)]
        stays = history[(r.client_id, Reservation.CHECKED_OUT)]
        lead = (r.check_in - timezone.localtime(r.created_at).date()).days
        if no_show:                                   # mots neutres : valables pour une cliente comme un client
            score += 40
            why.append('une absence sans prévenir' if no_show == 1 else f'{no_show} absences sans prévenir')
        if cancelled:
            score += min(30, 15 * cancelled)
            why.append('une annulation' if cancelled == 1 else f'{cancelled} annulations')
        if lead > 60:
            score += 15
            why.append(f'réservation faite il y a {lead} jours')
        if r.status == Reservation.PENDING:
            score += 10
            why.append('réservation pas encore confirmée')
        if stays >= 2 and not no_show and cancelled <= 1:
            score -= 15
            why.append(f'{stays} séjours passés chez nous')
        score = max(0, min(100, score))
        if score >= RISK_MEDIUM:
            out.append({'res': r, 'score': score, 'level': 'high' if score >= RISK_HIGH else 'medium', 'why': why,
                        'others': 0})
    # une ligne par client : sa première arrivée, et le nombre de ses autres séjours de la semaine
    by_client = {}
    for x in sorted(out, key=lambda x: (-x['score'], x['res'].check_in)):
        first = by_client.get(x['res'].client_id)
        if first:
            first['others'] += 1
        else:
            by_client[x['res'].client_id] = x
    return list(by_client.values())[:limit]


# ------------------------------------------------------------------ hôtel, groupe
def hotel_outlook(hotel, today=None):
    """Tout ce qu'il faut sur un hôtel pour décider : prévision, prix, chiffre d'affaires, ménage."""
    fc = forecast(hotel, days=30, today=today)
    if not fc:
        return None
    return {'hotel': hotel, 'fc': fc, 'periods': demand_periods(fc['nights']), 'revenue': revenue(hotel, fc),
            'staffing': staffing(hotel, fc)}


def group_rows(hotels, today=None):
    rows = []
    for h in hotels:
        o = hotel_outlook(h, today)
        if not o:
            continue
        fc, peak = o['fc'], o['staffing']['peak']
        high = sum(p['nights'] for p in o['periods'] if p['kind'] == 'high')
        low = sum(p['nights'] for p in o['periods'] if p['kind'] == 'low')
        signal = ('high' if high >= 3 else 'low' if low >= 7 else 'ok')
        rows.append({**o, 'rooms': fc['capacity'], 'week': fc['week_rate'], 'month': fc['month_rate'],
                     'booked': fc['booked_rate'], 'high_nights': high, 'low_nights': low, 'signal': signal,
                     'gap': peak['gap'] if peak else 0})
    return rows


def weighted(rows, key):
    rooms = sum(r['rooms'] for r in rows)
    return round(sum(r[key] * r['rooms'] for r in rows) / rooms) if rooms else 0


# ------------------------------------------------------------------ contrôles des hôtels à vérifier
TUNISIA = (30.2, 37.6, 7.5, 11.7)      # latitude min, max, longitude min, max


def trust_checks(hotel):
    """Contrôles automatiques d'un hôtel en attente : une aide au super-administrateur, pas une décision."""
    from gestion_hotel.models import Hotel
    checks = []

    def add(ok, label, detail=''):
        checks.append({'ok': ok, 'label': label, 'detail': detail})
    desc = len(hotel.description or '')
    add(desc >= 200, 'Description détaillée', f'{desc} caractères')
    photos = hotel.gallery.count()
    add(photos >= 5, 'Photos', f'{photos} photo(s)')
    docs = hotel.documents.count()
    add(docs >= 2, 'Pièces justificatives', f'{docs} pièce(s)')
    if hotel.latitude is not None and hotel.longitude is not None:
        lat, lng = float(hotel.latitude), float(hotel.longitude)
        inside = TUNISIA[0] <= lat <= TUNISIA[1] and TUNISIA[2] <= lng <= TUNISIA[3]
        add(inside, 'Position en Tunisie', f'{lat:.3f}, {lng:.3f}')
        city = _city_xy(hotel.city)
        if city and inside:
            from .matching import distance_km
            km = distance_km((lat, lng), city)
            add(km <= 25, 'Position proche de la ville déclarée', f'{round(km)} km de {hotel.city}')
    else:
        add(False, 'Position sur la carte', 'non fournie')
    same = Hotel.objects.filter(name__iexact=hotel.name).exclude(pk=hotel.pk).count()
    add(same == 0, 'Nom unique', 'aucun autre hôtel de ce nom' if not same else f'{same} hôtel(s) du même nom')
    phone = (hotel.phone or '').replace(' ', '')
    add(phone.startswith('+216') and len(phone) == 12, 'Téléphone tunisien', hotel.phone or 'absent')
    age = (timezone.now() - hotel.owner.date_joined).days if hotel.owner_id else 0
    add(age >= 1, 'Compte du propriétaire', f'créé il y a {age} jour(s)')
    score = round(100 * sum(c['ok'] for c in checks) / len(checks))
    return {'hotel': hotel, 'checks': checks, 'score': score,
            'level': 'ok' if score >= 80 else 'warn' if score >= 55 else 'bad'}


def _city_xy(city):
    from .matching import _coords_of_city
    return _coords_of_city(city)


# ------------------------------------------------------------------ marché de l'emploi
def job_market(today=None):
    from account.models import ROLE_CHOICES, STAFF_ROLES
    from gestion_rh import recruitment as R
    from gestion_rh.models import JobOffer
    from .matching import rank_candidates
    labels = dict(ROLE_CHOICES)
    seekers = Counter(R.job_seekers().values_list('role', flat=True))
    offers = list(JobOffer.objects.visible().select_related('hotel'))
    rows, hard = [], []
    for role in STAFF_ROLES:
        mine = [o for o in offers if o.role == role]
        rows.append({'role': role, 'label': labels.get(role, role), 'seekers': seekers.get(role, 0),
                     'positions': sum(o.positions for o in mine), 'offers': len(mine)})
    pool = list(R.job_seekers().select_related('staff_profile'))
    for o in offers:
        ranked = rank_candidates(o, [u for u in pool if u.role == o.role], today)
        best = ranked[0][1].score if ranked else 0
        good = sum(1 for _, m in ranked if m.score >= 55)
        hard.append({'offer': o, 'best': best, 'good': good, 'top': ranked[0][0] if ranked else None})
    return {'rows': rows, 'offers': sorted(hard, key=lambda x: x['best'])}


def model_card():
    from gestion_hotel import forecast as F
    from . import matching as M
    loaded = F._model()
    meta = loaded[1] if loaded else None
    errors = []
    if meta:
        scores = meta.get('test_scores', {}).get(meta.get('model'), {}).get('MAPE_%_by_horizon', {})
        errors = sorted(((int(h), v) for h, v in scores.items()))
    return {'forecast': meta, 'errors': errors, 'criteria': M.CRITERIA, 'text_full_at': M.TEXT_FULL_AT,
            'rooms_per_cleaner': ROOMS_PER_CLEANER, 'high': HIGH, 'low': LOW, 'busy': BUSY,
            'risk_high': RISK_HIGH, 'risk_medium': RISK_MEDIUM}
