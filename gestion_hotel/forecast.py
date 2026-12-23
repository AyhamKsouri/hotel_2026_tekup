"""Prévision du taux d'occupation des prochaines nuits (US26–US28).

Le modèle (ml/models/occupancy_pickup.joblib, XGBoost) a appris sur 119 390 réservations réelles de deux hôtels
comment le remplissage d'une nuit évolue entre les réservations déjà enregistrées et le chiffre final.
Pour chaque nuit à venir on lui donne : les chambres déjà réservées (en part de la capacité), le nombre de
jours restants et le calendrier. Tout le cheminement (données, nettoyage, comparaison des modèles) : ml/NOTES.md.

Si les bibliothèques ML (requirements-ml.txt) ou le fichier du modèle manquent, forecast() renvoie None et
l'application n'affiche simplement pas de prévision.
"""
import json
import math
from datetime import timedelta
from functools import lru_cache

from django.conf import settings
from django.utils import timezone

from gestion_rooms.models import Reservation

MODEL_PATH = settings.BASE_DIR / 'ml' / 'models' / 'occupancy_pickup.joblib'
MAX_HORIZON = 60          # le modèle n'a pas appris au-delà


@lru_cache(maxsize=1)
def _model():
    try:
        import joblib
        import pandas  # noqa: F401  (le modèle attend un tableau pandas avec le nom des colonnes)
        meta = json.loads(MODEL_PATH.with_suffix('.json').read_text(encoding='utf-8'))
        return joblib.load(MODEL_PATH), meta
    except Exception:          # pas de xgboost/pandas, ou modèle pas encore entraîné
        return None


def available():
    return _model() is not None


def _features(nights, today, booked_rates):
    import pandas as pd
    rows = []
    for d, rate in zip(nights, booked_rates):
        doy = d.timetuple().tm_yday
        rows.append({'horizon': (d - today).days, 'otb_rate': rate, 'dow': d.weekday(), 'month': d.month,
                     'weekofyear': d.isocalendar()[1], 'doy_sin': math.sin(2 * math.pi * doy / 365.25),
                     'doy_cos': math.cos(2 * math.pi * doy / 365.25), 'is_weekend': int(d.weekday() >= 5)})
    return pd.DataFrame(rows)


def booked_per_night(hotel, nights):
    """Chambres déjà tenues (réclamées, confirmées ou occupées) pour chaque nuit."""
    first, last = nights[0], nights[-1]
    stays = (Reservation.objects.active().filter(room__hotel=hotel, check_in__lte=last, check_out__gt=first)
             .values_list('check_in', 'check_out'))
    count = dict.fromkeys(nights, 0)
    for check_in, check_out in stays:
        d = max(check_in, first)
        while d < check_out and d <= last:
            count[d] += 1
            d += timedelta(days=1)
    return [count[d] for d in nights]


def forecast(hotel, days=30, today=None):
    """Les `days` prochaines nuits (à partir de demain) : réservées, prévues, et un résumé. None si indisponible."""
    loaded = _model()
    capacity = hotel.rooms.count()
    if loaded is None or not capacity:
        return None
    model, meta = loaded
    today = today or timezone.localdate()
    nights = [today + timedelta(days=i) for i in range(1, min(days, MAX_HORIZON) + 1)]
    booked = booked_per_night(hotel, nights)
    X = _features(nights, today, [min(b / capacity, 1) for b in booked])[meta['features']]
    rates = model.predict(X)
    out = []
    for d, b, rate in zip(nights, booked, rates):
        # le modèle prévoit le remplissage final ; on n'affiche jamais moins que ce qui est déjà réservé
        final = min(max(round(float(rate) * capacity), b), capacity)
        out.append({'date': d, 'booked': b, 'forecast': final, 'extra': final - b,
                    'rate': round(100 * final / capacity), 'booked_rate': round(100 * b / capacity),
                    'h_booked': round(100 * b / capacity, 1), 'h_extra': round(100 * (final - b) / capacity, 1),
                    'weekend': d.weekday() >= 5, 'monday': d.weekday() == 0})
    week = out[:7]
    peak = max(out, key=lambda n: n['rate'])
    return {'nights': out, 'capacity': capacity, 'model': meta.get('model', ''),
            'week_rooms': round(sum(n['forecast'] for n in week) / len(week)),
            'month_rooms': round(sum(n['forecast'] for n in out) / len(out)),
            'month_booked_rooms': round(sum(n['booked'] for n in out) / len(out)),
            'week_rate': round(sum(n['rate'] for n in week) / len(week)),
            'month_rate': round(sum(n['rate'] for n in out) / len(out)),
            'booked_rate': round(sum(n['booked_rate'] for n in out) / len(out)), 'peak': peak}
