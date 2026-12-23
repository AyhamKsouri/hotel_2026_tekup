"""Étape 4 — Prédire, au moment de la réservation, si elle sera annulée.
On écarte ce qui n'est connu qu'après coup (statut final, chambre attribuée, modifications) et deux
colonnes trompeuses du jeu de données (pays, type de dépôt « Non Refund », voir NOTES.md).
Trois jeux de variables : « complet honnête », « disponible dans notre application », et un modèle de référence.
Train : arrivées jusqu'au 31/12/2016 ; test : 2017."""
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from common import PALETTE, ROOT, chart_style, load_clean

chart_style()

REP, FIG, MOD = ROOT / 'reports', ROOT / 'reports' / 'figures', ROOT / 'models'
SEED = 42
df = load_clean()
df['arrival_month'] = df.arrival.dt.month
df['arrival_dow'] = df.arrival.dt.dayofweek
df['is_resort'] = (df.hotel == 'Resort Hotel').astype(int)
df['meal'] = df.meal.replace({'Undefined': 'SC'})                     # « Undefined » = sans repas (doc. des auteurs)
df['adr_per_person'] = df.adr / (df.adults + df.children).clip(lower=1)
train, test = df[df.arrival < '2017-01-01'], df[df.arrival >= '2017-01-01']

FULL_NUM = ['lead_time', 'stays_in_weekend_nights', 'stays_in_week_nights', 'adults', 'children', 'babies',
            'is_repeated_guest', 'previous_cancellations', 'previous_bookings_not_canceled', 'adr',
            'required_car_parking_spaces', 'total_of_special_requests', 'days_in_waiting_list', 'arrival_month',
            'arrival_dow', 'is_resort']
FULL_CAT = ['meal', 'market_segment', 'distribution_channel', 'reserved_room_type', 'customer_type']
# ce que notre application connaît pour chaque réservation (voir gestion_hotel/predictions.py)
APP_NUM = ['lead_time', 'stays_in_weekend_nights', 'stays_in_week_nights', 'adults', 'children', 'is_repeated_guest',
           'previous_cancellations', 'previous_bookings_not_canceled', 'adr', 'arrival_month', 'arrival_dow', 'is_resort']
APP_CAT = ['meal']


def pipe(model, num, cat, scale=False):
    pre = ColumnTransformer([('num', StandardScaler() if scale else 'passthrough', num),
                             ('cat', OneHotEncoder(handle_unknown='ignore', min_frequency=50), cat)])
    return Pipeline([('pre', pre), ('model', model)])


def evaluate(p, y):
    pred = (p >= 0.5).astype(int)
    return {'ROC_AUC': round(roc_auc_score(y, p), 3), 'PR_AUC': round(average_precision_score(y, p), 3),
            'precision@0.5': round(precision_score(y, pred), 3), 'recall@0.5': round(recall_score(y, pred), 3),
            'F1@0.5': round(f1_score(y, pred), 3)}


rows, fitted = [], {}
models = {
    'Régression logistique': lambda: LogisticRegression(max_iter=2000, class_weight='balanced'),
    'Random Forest': lambda: RandomForestClassifier(n_estimators=400, min_samples_leaf=3, n_jobs=-1,
                                                    class_weight='balanced_subsample', random_state=SEED),
    'XGBoost': lambda: XGBClassifier(n_estimators=600, learning_rate=0.05, max_depth=6, subsample=0.9,
                                     colsample_bytree=0.8, random_state=SEED, eval_metric='logloss'),
}
for feat_name, num, cat in (('complet (honnête)', FULL_NUM, FULL_CAT), ('disponible dans l\'app', APP_NUM, APP_CAT)):
    for mname, make in models.items():
        m = pipe(make(), num, cat, scale=mname.startswith('Régression'))
        m.fit(train[num + cat], train.is_canceled)
        p = m.predict_proba(test[num + cat])[:, 1]
        rows.append({'variables': feat_name, 'modèle': mname, **evaluate(p, test.is_canceled)})
        fitted[(feat_name, mname)] = (m, p)
# référence « trop belle » : avec pays et type de dépôt (fuite d'information connue du jeu de données)
leaky_num, leaky_cat = FULL_NUM, FULL_CAT + ['country', 'deposit_type']
m = pipe(models['XGBoost'](), leaky_num, leaky_cat)
m.fit(train[leaky_num + leaky_cat], train.is_canceled)
rows.append({'variables': 'avec pays + dépôt (fuite)', 'modèle': 'XGBoost',
             **evaluate(m.predict_proba(test[leaky_num + leaky_cat])[:, 1], test.is_canceled)})

res = pd.DataFrame(rows)
res.to_csv(REP / '04_cancellation_metrics.csv', index=False)
print(res.to_string(index=False))

# importance des variables (XGBoost, variables de l'app)
best_app = fitted[('disponible dans l\'app', 'XGBoost')][0]
names = best_app.named_steps['pre'].get_feature_names_out()
imp = pd.Series(best_app.named_steps['model'].feature_importances_, index=names).sort_values().tail(12)
fig, ax = plt.subplots(figsize=(8, 5))
imp = imp.rename(lambda s: s.split('__', 1)[1])
ax.barh(imp.index, imp.values, height=0.5, color=PALETTE[0])
ax.grid(axis='x'); ax.grid(axis='y', visible=False)
ax.set_title('Poids des variables dans le risque d\'annulation\n(XGBoost, variables connues de l\'application)')
ax.set_xlabel('importance (gain relatif)')
fig.tight_layout(); fig.savefig(FIG / '04_feature_importance_app.png', dpi=120); plt.close(fig)
# risque prédit par tranche vs taux réel (calibration)
p = fitted[('disponible dans l\'app', 'XGBoost')][1]
cal = pd.DataFrame({'p': p, 'y': test.is_canceled.values})
cal['bin'] = pd.cut(cal.p, [0, .2, .4, .6, .8, 1], include_lowest=True)
calib = cal.groupby('bin', observed=True).agg(predit=('p', 'mean'), reel=('y', 'mean'), n=('y', 'size')).round(3)
calib.to_csv(REP / '04_calibration_app.csv')
print('\nCalibration (modèle de l\'app) :\n', calib.to_string())
(REP / '04_cancellation_summary.json').write_text(json.dumps({
    'train_rows': len(train), 'test_rows': len(test), 'test_cancel_rate': round(float(test.is_canceled.mean()), 3),
    'results': rows}, indent=1, ensure_ascii=False), encoding='utf-8')
