"""Chargement et nettoyage communs (décisions détaillées dans NOTES.md, étape 2)."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'data' / 'raw' / 'hotels.csv'
MONTHS = {m: i for i, m in enumerate(['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                      'September', 'October', 'November', 'December'], 1)}
# jours fériés portugais fixes (les hôtels du jeu de données sont au Portugal)
PT_HOLIDAYS = ['01-01', '04-25', '05-01', '06-10', '08-15', '10-05', '11-01', '12-01', '12-08', '12-25']


def load_clean():
    df = pd.read_csv(RAW)
    n0 = len(df)
    df['children'] = df['children'].fillna(0)
    df['country'] = df['country'].fillna('UNK')
    df['agent'] = df['agent'].fillna(0)
    df['company'] = df['company'].fillna(0)
    guests = df.adults + df.children + df.babies
    df = df[(guests > 0) & (df.adr >= 0) & (df.adr <= 1000)].copy()          # 180 + 2 lignes impossibles
    df['arrival'] = pd.to_datetime(dict(year=df.arrival_date_year, month=df.arrival_date_month.map(MONTHS),
                                        day=df.arrival_date_day_of_month))
    df['nights'] = df.stays_in_weekend_nights + df.stays_in_week_nights
    df['departure'] = df.arrival + pd.to_timedelta(df.nights, unit='D')
    df['booking_date'] = df.arrival - pd.to_timedelta(df.lead_time, unit='D')
    status_date = pd.to_datetime(df.reservation_status_date)
    df['cancel_date'] = status_date.where(df.is_canceled == 1)
    df.attrs['dropped'] = n0 - len(df)
    return df


# palette catégorielle validée (ordre fixe, jamais recyclé) et encres du site
PALETTE = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']
INK, INK2, INK3 = '#111827', '#4b5565', '#6b7487'


def chart_style():
    import matplotlib as mpl
    mpl.rcParams.update({
        'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#d1d5db', 'axes.grid': True,
        'axes.grid.axis': 'y', 'grid.color': '#e8ebf0', 'grid.linewidth': .8, 'axes.axisbelow': True,
        'axes.labelcolor': INK2, 'xtick.color': INK2, 'ytick.color': INK2, 'text.color': INK,
        'axes.titlesize': 12, 'axes.titlelocation': 'left', 'axes.titlepad': 12, 'font.size': 10,
        'legend.frameon': False, 'lines.linewidth': 2, 'lines.solid_capstyle': 'round',
        'axes.prop_cycle': mpl.cycler(color=PALETTE), 'figure.dpi': 120, 'savefig.dpi': 120})


def calendar_features(dates):
    d = pd.DatetimeIndex(dates)
    md = d.strftime('%m-%d')
    return pd.DataFrame({
        'dow': d.dayofweek, 'month': d.month, 'weekofyear': d.isocalendar().week.astype(int).values,
        'doy_sin': np.sin(2 * np.pi * d.dayofyear / 365.25), 'doy_cos': np.cos(2 * np.pi * d.dayofyear / 365.25),
        'is_weekend': (d.dayofweek >= 5).astype(int), 'is_holiday': md.isin(PT_HOLIDAYS).astype(int),
    }, index=d)
