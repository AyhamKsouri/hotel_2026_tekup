"""Étape 5 — Le modèle livré à l'application : prévision du taux d'occupation final d'une nuit, à partir
des réservations déjà enregistrées (taux « on the books »), de l'horizon (jours restants) et du calendrier.
Entraîné sur les taux (pas les chambres) pour servir à des hôtels de toute taille ; sans fériés portugais.
Écrit models/occupancy_pickup.joblib et models/occupancy_pickup.json."""
import json
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor

from common import ROOT, calendar_features, load_clean

SPLIT = pd.Timestamp('2017-03-01')
HORIZONS = [1, 2, 3, 5, 7, 10, 14, 21, 30, 45, 60]
FEATURES = ['horizon', 'otb_rate', 'dow', 'month', 'weekofyear', 'doy_sin', 'doy_cos', 'is_weekend']
START, END = pd.Timestamp('2015-07-15'), pd.Timestamp('2017-08-31')
SEED = 42

df = load_clean()
stays = df[df.nights > 0]
idx = np.repeat(stays.index.values, stays.nights.values)
night = stays.loc[idx]
off = night.groupby(level=0).cumcount().values
nights = pd.DataFrame({'hotel': night.hotel.values, 'date': night.arrival.values + pd.to_timedelta(off, unit='D'),
                       'booking_date': night.booking_date.values, 'cancel_date': night.cancel_date.values,
                       'canceled': night.is_canceled.values})
nights = nights[(nights.date >= START) & (nights.date <= END)]
final = nights[nights.canceled == 0].groupby(['hotel', 'date']).size().rename('occupied')
cap = final.groupby('hotel').quantile(0.995).round()

frames = []
for h in HORIZONS:
    asof = nights.date - pd.to_timedelta(h, unit='D')
    ok = (nights.booking_date <= asof) & (nights.cancel_date.isna() | (nights.cancel_date > asof))
    otb = nights[ok].groupby(['hotel', 'date']).size().rename('otb')
    f = final.to_frame().join(otb, how='left').fillna({'otb': 0}).reset_index()
    f['horizon'] = h
    frames.append(f)
data = pd.concat(frames, ignore_index=True)
data['capacity'] = data.hotel.map(cap)
data['otb_rate'] = data.otb / data.capacity
data['target'] = (data.occupied / data.capacity).clip(upper=1)
cal = calendar_features(data.date)
for c in ['dow', 'month', 'weekofyear', 'doy_sin', 'doy_cos', 'is_weekend']:
    data[c] = cal[c].values
tr, te = data[data.date < SPLIT], data[data.date >= SPLIT]

candidates = {
    'Random Forest': RandomForestRegressor(n_estimators=200, min_samples_leaf=5, max_depth=16, random_state=SEED,
                                           n_jobs=-1),
    'XGBoost': XGBRegressor(n_estimators=600, learning_rate=0.03, max_depth=5, subsample=0.8, colsample_bytree=0.9,
                            random_state=SEED),
}
scores = {}
for name, model in candidates.items():
    model.fit(tr[FEATURES], tr.target)
    p = np.clip(model.predict(te[FEATURES]), 0, 1)
    err = te.assign(p=p, ae=np.abs(te.target - p))
    by_h = err.groupby('horizon').apply(lambda g: np.mean(np.abs(g.target - g.p) / np.maximum(g.target, 0.01)) * 100,
                                        include_groups=False)
    scores[name] = {'MAE_points': round(float(err.ae.mean() * 100), 2),
                    'MAPE_%_by_horizon': {int(k): round(float(v), 1) for k, v in by_h.items()}}
    print(name, scores[name])

best = min(scores, key=lambda k: scores[k]['MAE_points'])
# Le Random Forest est à peine plus précis (≈ 0,1 point) mais 10 fois plus lourd : on livre XGBoost à l'application
# (rapide, quelques Mo, même erreur de 7 à 60 jours) et on garde le Random Forest à côté pour comparaison.
for name, fname in (('Random Forest', 'occupancy_pickup_rf.joblib'), ('XGBoost', 'occupancy_pickup.joblib')):
    candidates[name].fit(data[FEATURES], data.target)                 # modèle final : toute la période
    joblib.dump(candidates[name], ROOT / 'models' / fname, compress=3)
    print(name, 'fichier', round((ROOT / 'models' / fname).stat().st_size / 1024), 'Ko')
shipped = 'XGBoost'
path = ROOT / 'models' / 'occupancy_pickup.joblib'
meta = {'model': shipped, 'best_on_test': best, 'features': FEATURES, 'horizons_trained': HORIZONS, 'target': 'taux d\'occupation final',
        'trained_on': 'Hotel booking demand (Antonio, Almeida & Nunes, 2019), 2 hôtels, 15/07/2015–31/08/2017',
        'test_period': '01/03/2017–31/08/2017', 'test_scores': scores, 'created': datetime.now().isoformat(timespec='seconds'),
        'size_kb': round(path.stat().st_size / 1024)}
(ROOT / 'models' / 'occupancy_pickup.json').write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding='utf-8')
print('livré :', shipped, '| meilleur au test :', best)
