"""Étape 2 — De la liste des réservations à l'occupation de chaque nuit, et au « pick-up » :
combien de chambres étaient déjà réservées h jours avant la nuit (h = 0, 7, 14, 30, 60).
Écrit data/processed/occupancy_daily.csv et data/processed/otb.csv."""
import json

import numpy as np
import pandas as pd

from common import ROOT, load_clean

OUT = ROOT / 'data' / 'processed'
OUT.mkdir(parents=True, exist_ok=True)
HORIZONS = [0, 7, 14, 30, 60]
START, END = pd.Timestamp('2015-07-15'), pd.Timestamp('2017-08-31')   # bords tronqués : séjours incomplets

df = load_clean()
stays = df[df.nights > 0]
# une ligne par nuit occupée par chaque réservation
idx = np.repeat(stays.index.values, stays.nights.values)
night = stays.loc[idx]
offset = night.groupby(level=0).cumcount().values
nights = pd.DataFrame({
    'hotel': night.hotel.values,
    'date': night.arrival.values + pd.to_timedelta(offset, unit='D'),
    'booking_date': night.booking_date.values, 'cancel_date': night.cancel_date.values,
    'canceled': night.is_canceled.values})
nights = nights[(nights.date >= START) & (nights.date <= END)]

daily = (nights[nights.canceled == 0].groupby(['hotel', 'date']).size().rename('occupied').reset_index())
# capacité inconnue : estimée par le 99,5e centile des chambres occupées (noté dans NOTES.md)
capacity = daily.groupby('hotel').occupied.quantile(0.995).round().astype(int).to_dict()
daily['capacity'] = daily.hotel.map(capacity)
daily['occ_rate'] = (daily.occupied / daily.capacity).clip(upper=1)

rows = []
for h in HORIZONS:
    asof = nights.date - pd.to_timedelta(h, unit='D')
    on_books = (nights.booking_date <= asof) & (nights.cancel_date.isna() | (nights.cancel_date > asof))
    otb = nights[on_books].groupby(['hotel', 'date']).size().rename('otb').reset_index()
    otb['horizon'] = h
    rows.append(otb)
otb = pd.concat(rows).merge(daily[['hotel', 'date', 'occupied', 'capacity']], on=['hotel', 'date'], how='right')
otb['otb'] = otb.otb.fillna(0)
daily.to_csv(OUT / 'occupancy_daily.csv', index=False)
otb.to_csv(OUT / 'otb.csv', index=False)
summary = {'dropped_rows': df.attrs['dropped'], 'nights_rows': int(len(nights)), 'capacity_estimate': capacity,
           'days_per_hotel': daily.groupby('hotel').size().to_dict(),
           'mean_occupancy_rate': daily.groupby('hotel').occ_rate.mean().round(3).to_dict(),
           'mean_otb_share_of_final': otb.assign(s=otb.otb / otb.occupied.replace(0, np.nan))
           .groupby('horizon').s.mean().round(3).to_dict()}
(ROOT / 'reports' / '02_occupancy.json').write_text(json.dumps(summary, indent=2, default=str), encoding='utf-8')
print(json.dumps(summary, indent=1, default=str))
