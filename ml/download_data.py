"""Télécharge le jeu de données « Hotel booking demand » dans ml/data/raw/ et vérifie son empreinte SHA-256.

Source : Antonio, N., de Almeida, A., & Nunes, L. (2019). Hotel booking demand datasets. Data in Brief, 22, 41–49.
https://doi.org/10.1016/j.dib.2018.11.126 — licence CC BY 4.0. Copie utilisée : TidyTuesday (11/02/2020).
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

URL = 'https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2020/2020-02-11/hotels.csv'
SHA256 = '7c2ae42a7353905ea136e5c2287f17c92c5435826598bfbb8491c6f0c7b1fc06'
DEST = Path(__file__).resolve().parent / 'data' / 'raw' / 'hotels.csv'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


if __name__ == '__main__':
    if DEST.exists() and sha256(DEST) == SHA256:
        sys.exit(f'Déjà présent et vérifié : {DEST}')
    DEST.parent.mkdir(parents=True, exist_ok=True)
    tmp = DEST.with_suffix('.part')
    urllib.request.urlretrieve(URL, tmp)
    if sha256(tmp) != SHA256:
        tmp.unlink()
        sys.exit('Empreinte différente : fichier refusé (la source a peut-être changé).')
    tmp.replace(DEST)
    print(f'OK : {DEST} ({DEST.stat().st_size / 1e6:.1f} Mo)')
