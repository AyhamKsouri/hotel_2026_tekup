"""Étape 1 — Comprendre les données « Hotel booking demand » (Antonio, Almeida & Nunes, 2019, CC BY 4.0).
Écrit ml/reports/01_profile.json et des figures dans ml/reports/figures/."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

from common import PALETTE, chart_style

chart_style()

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'data' / 'raw' / 'hotels.csv'
OUT = ROOT / 'reports'
FIG = OUT / 'figures'

df = pd.read_csv(RAW)
months = {m: i for i, m in enumerate(['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                      'September', 'October', 'November', 'December'], 1)}
df['arrival'] = pd.to_datetime(dict(year=df.arrival_date_year, month=df.arrival_date_month.map(months),
                                    day=df.arrival_date_day_of_month))
df['nights'] = df.stays_in_weekend_nights + df.stays_in_week_nights

profile = {
    'rows': int(len(df)), 'columns': int(df.shape[1]),
    'hotels': df.hotel.value_counts().to_dict(),
    'arrival_range': [str(df.arrival.min().date()), str(df.arrival.max().date())],
    'cancel_rate': round(float(df.is_canceled.mean()), 4),
    'cancel_rate_by_hotel': df.groupby('hotel').is_canceled.mean().round(4).to_dict(),
    'missing': {c: int(n) for c, n in df.isna().sum().items() if n},
    'missing_text_NULL': {c: int((df[c].astype(str) == 'NULL').sum()) for c in ('agent', 'company')},
    'zero_guests': int(((df.adults + df.children.fillna(0) + df.babies) == 0).sum()),
    'zero_nights': int((df.nights == 0).sum()),
    'adr': df.adr.describe().round(2).to_dict(),
    'adr_negative': int((df.adr < 0).sum()), 'adr_over_1000': int((df.adr > 1000).sum()),
    'lead_time': df.lead_time.describe().round(1).to_dict(),
    'nights': df.nights.describe().round(2).to_dict(),
    'deposit_type': df.deposit_type.value_counts().to_dict(),
    'cancel_by_deposit': df.groupby('deposit_type').is_canceled.mean().round(3).to_dict(),
    'market_segment': df.market_segment.value_counts().to_dict(),
    'top_countries': df.country.value_counts().head(8).to_dict(),
    'cancel_rate_PRT_vs_other': [round(float(df[df.country == 'PRT'].is_canceled.mean()), 3),
                                 round(float(df[df.country != 'PRT'].is_canceled.mean()), 3)],
}
(OUT / '01_profile.json').write_text(json.dumps(profile, indent=2, default=str), encoding='utf-8')

# arrivées par mois et par hôtel
fig, ax = plt.subplots(figsize=(10, 4))
(df.set_index('arrival').groupby('hotel').resample('MS').size().unstack(0)
 .plot(ax=ax, color=PALETTE[:2]))
ax.set_title('Réservations par mois d\'arrivée (annulées comprises)'); ax.set_xlabel(''); ax.set_ylabel('réservations')
ax.legend(title=None)
fig.tight_layout(); fig.savefig(FIG / '01_bookings_per_month.png', dpi=120); plt.close(fig)

# taux d'annulation selon le délai de réservation
bins = [-1, 7, 30, 90, 180, 365, 800]
fig, ax = plt.subplots(figsize=(8, 4))
rate = df.groupby(pd.cut(df.lead_time, bins), observed=True).is_canceled.mean() * 100
labels = ['0–7 j', '8–30 j', '31–90 j', '91–180 j', '181–365 j', '> 365 j']
ax.bar(labels, rate.values, width=0.5, color=PALETTE[0])
ax.set_title('Taux d\'annulation selon le délai entre réservation et arrivée'); ax.set_ylabel('réservations annulées (%)')
ax.set_ylim(0, 100)
fig.tight_layout(); fig.savefig(FIG / '01_cancel_by_lead_time.png', dpi=120); plt.close(fig)
print(json.dumps({k: profile[k] for k in ('rows', 'hotels', 'arrival_range', 'cancel_rate', 'cancel_rate_by_hotel',
                                          'missing', 'zero_guests', 'adr_negative', 'adr_over_1000',
                                          'cancel_by_deposit', 'cancel_rate_PRT_vs_other')}, indent=1, default=str))
