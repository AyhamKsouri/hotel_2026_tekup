"""Étape 3 — Prévision de l'occupation (US26–US28) : on compare, nuit par nuit, sur mars–août 2017 :
  base « même jour l'an dernier », pick-up classique, Prophet, Random Forest et XGBoost
  (avec et sans les réservations déjà enregistrées), pour des horizons de 7, 14, 30 et 60 jours.
Écrit reports/03_forecast_metrics.csv, des figures, et le modèle retenu pour l'application."""
import json
import logging
import warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from prophet import Prophet
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor

from common import INK, INK3, PALETTE, ROOT, calendar_features, chart_style

chart_style()

warnings.filterwarnings('ignore')
logging.getLogger('cmdstanpy').setLevel(logging.WARNING)
logging.getLogger('prophet').setLevel(logging.WARNING)
PROC, REP, FIG = ROOT / 'data' / 'processed', ROOT / 'reports', ROOT / 'reports' / 'figures'
SPLIT = pd.Timestamp('2017-03-01')
HORIZONS = [7, 14, 30, 60]
SEED = 42

daily = pd.read_csv(PROC / 'occupancy_daily.csv', parse_dates=['date'])
otb = pd.read_csv(PROC / 'otb.csv', parse_dates=['date'])
CAL = ['dow', 'month', 'weekofyear', 'doy_sin', 'doy_cos', 'is_weekend', 'is_holiday']


def frame(hotel, h):
    d = daily[daily.hotel == hotel].set_index('date').sort_index()
    o = otb[(otb.hotel == hotel) & (otb.horizon == h)].set_index('date').otb
    X = calendar_features(d.index)
    X['otb_rate'] = (o.reindex(d.index).fillna(0) / d.capacity).values
    X['lag364_rate'] = d.occ_rate.shift(364).values          # même jour de semaine, un an avant
    return X, d.occupied, d.capacity.iloc[0]


def metrics(y, p, cap):
    y, p = np.asarray(y, float), np.asarray(p, float)
    return {'MAE_rooms': round(float(np.mean(np.abs(y - p))), 2),
            'MAPE_%': round(float(np.mean(np.abs(y - p) / np.maximum(y, 1)) * 100), 2),
            'MAE_points': round(float(np.mean(np.abs(y - p)) / cap * 100), 2)}


results, preds_plot = [], {}
for hotel in sorted(daily.hotel.unique()):
    d = daily[daily.hotel == hotel].set_index('date').sort_index()
    train_y, test_y = d.occupied[d.index < SPLIT], d.occupied[d.index >= SPLIT]
    cap = int(d.capacity.iloc[0])
    # Prophet : une seule prévision longue (il n'utilise pas les réservations déjà faites)
    m = Prophet(yearly_seasonality=True, weekly_seasonality=True, daily_seasonality=False)
    m.add_country_holidays(country_name='PT')
    m.fit(pd.DataFrame({'ds': train_y.index, 'y': train_y.values}))
    p_prophet = m.predict(pd.DataFrame({'ds': test_y.index})).yhat.clip(0, cap).values
    p_naive = d.occupied.shift(364)[d.index >= SPLIT].fillna(d.occupied.mean()).values
    for h in HORIZONS:
        X, y, _ = frame(hotel, h)
        tr, te = X.index < SPLIT, X.index >= SPLIT
        row = lambda name, p: results.append({'hotel': hotel, 'horizon': h, 'model': name, **metrics(y[te], p, cap)})
        row('Même jour l\'an dernier', p_naive)
        row('Prophet', p_prophet)
        # pick-up classique : réservations déjà là + rattrapage moyen (par jour de semaine) observé à l'entraînement
        pickup = (y[tr] - X.otb_rate[tr] * cap).groupby(X.dow[tr]).mean()
        row('Pick-up classique', (X.otb_rate[te] * cap + X.dow[te].map(pickup)).clip(0, cap))
        for name, cols in (('calendrier', CAL), ('pick-up', CAL + ['otb_rate'])):
            for algo, model in (('Random Forest', RandomForestRegressor(n_estimators=400, min_samples_leaf=3,
                                                                       random_state=SEED, n_jobs=-1)),
                                ('XGBoost', XGBRegressor(n_estimators=500, learning_rate=0.03, max_depth=4,
                                                         subsample=0.8, colsample_bytree=0.9, random_state=SEED))):
                model.fit(X.loc[tr, cols], y[tr] / cap)
                p = (model.predict(X.loc[te, cols]) * cap).clip(0, cap)
                row(f'{algo} ({name})', p)
                if hotel == 'Resort Hotel' and h == 30:
                    preds_plot[f'{algo} ({name})'] = p
        if hotel == 'Resort Hotel' and h == 30:
            preds_plot['Prophet'] = p_prophet
            preds_plot['_actual'] = y[te].values
            preds_plot['_dates'] = y[te].index

res = pd.DataFrame(results)
res.to_csv(REP / '03_forecast_metrics.csv', index=False)
table = res.pivot_table(index='model', columns='horizon', values='MAPE_%', aggfunc='mean').round(1)
table['moyenne'] = table.mean(axis=1).round(1)
table = table.sort_values('moyenne')
table.to_csv(REP / '03_forecast_mape_by_horizon.csv')
print('MAPE (%) moyenne des 2 hôtels, par horizon :\n', table.to_string())

# figure 1 : erreur selon l'horizon — le modèle livré, ses rivaux, et la base « an dernier » en ligne de référence
fig, ax = plt.subplots(figsize=(9, 4.8))
shown = ['XGBoost (pick-up)', 'Random Forest (pick-up)', 'Pick-up classique', 'Prophet']
ends = {}
for i, name in enumerate(shown):
    ax.plot(HORIZONS, table.loc[name, HORIZONS], marker='o', ms=6, mec='white', mew=2, color=PALETTE[i], label=name)
    ends[name] = table.loc[name, 60]
# étiquettes en bout de ligne, écartées quand elles se touchent
placed = []
for name in sorted(ends, key=ends.get):
    y = ends[name]
    while any(abs(y - q) < 0.28 for q in placed):
        y += 0.28
    placed.append(y)
    ax.annotate(f'{name}  {ends[name]:.1f} %', (60, ends[name]), xytext=(61.5, y), textcoords='data', va='center',
                fontsize=9, color=INK, annotation_clip=False)
base = table.loc["Même jour l'an dernier", 60]
ax.axhline(base, color=INK3, lw=1.5, ls=(0, (6, 4)))
ax.text(7, base + 0.12, f"Base : même jour l'an dernier  {base:.1f} %", fontsize=9, color=INK3)
ax.set_xticks(HORIZONS); ax.set_xlim(5, 61); ax.set_ylim(0, 8)
ax.set_xlabel('jours entre la prévision et la nuit prévue'); ax.set_ylabel('erreur moyenne (MAPE, %)')
ax.set_title('Erreur de prévision selon l\'horizon (test : mars–août 2017, deux hôtels)')
# chaque ligne est nommée à son extrémité : pas de légende
fig.tight_layout(); fig.subplots_adjust(right=0.7); fig.savefig(FIG / '03_mape_by_horizon.png'); plt.close(fig)
# figure 2 : réel vs prévu, Resort Hotel, 30 jours avant
fig, ax = plt.subplots(figsize=(11, 4.5))
ax.plot(preds_plot['_dates'], preds_plot['_actual'], color=INK, lw=1.6, label='réel')
for i, name in enumerate(('XGBoost (pick-up)', 'Prophet', 'Random Forest (calendrier)')):
    ax.plot(preds_plot['_dates'], preds_plot[name], lw=1.4, color=PALETTE[i], label=name)
ax.set_title('Resort Hotel : chambres occupées et prévisions faites 30 jours avant'); ax.set_ylabel('chambres occupées')
ax.legend(fontsize=9, ncol=4, loc='lower right')
fig.tight_layout(); fig.savefig(FIG / '03_actual_vs_forecast_resort_h30.png'); plt.close(fig)
(REP / '03_forecast_summary.json').write_text(json.dumps({'mape_by_horizon': table.reset_index().to_dict('records')},
                                                         indent=1, ensure_ascii=False), encoding='utf-8')
