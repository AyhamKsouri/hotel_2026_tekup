"""Rapprochement candidats ↔ offres d'emploi (« matching »).

Pour une offre et un professionnel du même métier, un score de 0 à 100 expliqué critère par critère :

  ce que disent l'offre et le profil (35 pts) : similarité TF-IDF (scikit-learn) entre l'intitulé, la description et
      le profil recherché de l'offre, et le titre, les compétences, les langues, la présentation et les expériences
      du candidat ; sans scikit-learn, part de mots communs ;
  expérience (20) : années d'expérience, rapportées à celles demandées dans l'offre (« 3 ans ») sinon à 5 ans ;
  distance (15) : entre la ville du candidat et l'hôtel ; pleine note sous 15 km, nulle à 150 km ; un candidat
      prêt à déménager garde au moins 70 % ;
  disponibilité (15) : disponible à la prise de poste, puis −1/60 par jour de retard ;
  salaire (10) : salaire souhaité dans la fourchette de l'offre ; au-dessus, la note baisse vite ;
  profil complet (5).

Ce n'est pas un modèle entraîné : il faudrait l'historique d'embauches réussies pour apprendre les poids. Les
poids et seuils sont réglables ici et décrits dans ml/NOTES.md (étape 9).
"""
import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import timedelta
from functools import lru_cache

from django.db.models import Count, Max
from django.utils import timezone

CRITERIA = (('text', 'Compétences et expériences', 35), ('experience', 'Années d\'expérience', 20),
            ('location', 'Distance à l\'hôtel', 15), ('availability', 'Disponibilité', 15),
            ('salary', 'Salaire souhaité', 10), ('profile', 'Profil complet', 5))
TEXT_FULL_AT = 0.30          # similarité cosinus à partir de laquelle le critère texte a la note maximale
NEAR_KM, FAR_KM = 15, 150
STRONG, GOOD = 75, 55        # niveaux affichés : fort, bon, faible

# coordonnées approximatives des villes tunisiennes (distance candidat ↔ hôtel quand l'hôtel n'a pas de position)
CITY_COORDS = {
    'tunis': (36.806, 10.181), 'ariana': (36.862, 10.195), 'ben arous': (36.754, 10.227), 'la marsa': (36.878, 10.325),
    'sidi bou said': (36.871, 10.341), 'carthage': (36.853, 10.323), 'bizerte': (37.274, 9.874),
    'nabeul': (36.456, 10.737), 'hammamet': (36.400, 10.616), 'yasmine hammamet': (36.372, 10.546),
    'sousse': (35.826, 10.637), 'port el kantaoui': (35.893, 10.596), 'monastir': (35.764, 10.811),
    'skanes': (35.770, 10.770), 'mahdia': (35.505, 11.062), 'sfax': (34.740, 10.760), 'kairouan': (35.678, 10.096),
    'gabes': (33.881, 10.098), 'djerba': (33.807, 10.845), 'houmt souk': (33.875, 10.857), 'midoun': (33.808, 10.993),
    'zarzis': (33.504, 11.112), 'medenine': (33.354, 10.505), 'tataouine': (32.929, 10.451), 'tozeur': (33.920, 8.134),
    'nefta': (33.873, 7.877), 'douz': (33.457, 9.020), 'kebili': (33.705, 8.969), 'gafsa': (34.425, 8.784),
    'tabarka': (36.954, 8.758), 'beja': (36.726, 9.182), 'jendouba': (36.501, 8.780), 'le kef': (36.182, 8.715),
    'kef': (36.182, 8.715), 'siliana': (36.085, 9.371), 'zaghouan': (36.403, 10.143), 'kasserine': (35.168, 8.836),
}
STOP_WORDS = sorted(set(
    'le la les un une des de du d l et ou a au aux en dans pour par sur avec sans ce cette ces son sa ses votre vos '
    'notre nos nous vous il elle on est sont etre qui que dont plus tres bien ans an mois jour jours semaine poste '
    'hotel hotels profil recherche recherchee souhaite apprecie appreciee bonne bon tout tous toute toutes etc'.split()))


def norm(text):
    text = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def tokens(text):
    return [w for w in norm(text).split() if len(w) > 2 and w not in STOP_WORDS and not w.isdigit()]


@dataclass
class Match:
    score: int = 0
    eligible: bool = True
    parts: list = field(default_factory=list)       # [{key, label, points, max, detail}]
    shared: list = field(default_factory=list)      # mots communs à l'offre et au profil

    @property
    def level(self):
        return 'strong' if self.score >= STRONG else 'good' if self.score >= GOOD else 'weak'

    # en mots, pour des recruteurs qui ne lisent pas des pourcentages
    @property
    def word(self):
        return ('Excellent profil' if self.score >= 85 else 'Très bon profil' if self.score >= 70
                else 'Bon profil' if self.score >= 55 else 'Profil moyen')

    @property
    def short(self):
        return self.word.replace(' profil', '').replace('Profil moyen', 'Moyen')

    level_label = word

    @property
    def dots(self):
        """Note sur 5 (points pleins) pour l'affichage."""
        return max(1, min(5, round(self.score / 20)))

    @property
    def dot_list(self):
        return [i < self.dots for i in range(5)]

    @property
    def reason_text(self):
        """Une phrase : ses deux meilleurs atouts."""
        parts = [('son profil correspond bien à l\'annonce' if p['key'] == 'text' else p['detail'])
                 for p in self.best_reasons(2)]
        if not parts:
            return ''
        parts = [x[0].lower() + x[1:] if x[:1].isalpha() and not x[:2].isupper() else x for x in parts]
        text = ', '.join(parts)
        return text[0].upper() + text[1:]

    def best_reasons(self, n=2):
        """Les critères les mieux notés, pour une explication courte."""
        ranked = sorted(self.parts, key=lambda p: p['points'] / p['max'], reverse=True)
        return [p for p in ranked[:n] if p['points'] / p['max'] >= .6]

    def weak_points(self, n=2):
        ranked = sorted(self.parts, key=lambda p: p['points'] / p['max'])
        return [p for p in ranked[:n] if p['points'] / p['max'] < .5]


# ------------------------------------------------------------------ textes
def offer_text(offer):
    return ' '.join([offer.title, offer.title, offer.description or '', offer.requirements or ''])


def profile_text(user):
    p = getattr(user, 'staff_profile', None)
    if p is None:
        return ''
    exps = ' '.join(f'{e.title} {e.description}' for e in p.experiences.all())
    return ' '.join([p.headline, p.headline, p.skills, p.skills, p.languages, p.about, exps])


def _corpus_key():
    from gestion_rh.models import JobOffer, StaffProfile
    o = JobOffer.objects.aggregate(n=Count('pk'), last=Max('created_at'))
    p = StaffProfile.objects.aggregate(n=Count('pk'), last=Max('updated_at'))
    return (o['n'], str(o['last']), p['n'], str(p['last']))


@lru_cache(maxsize=2)
def _vectorizer(key):
    """TF-IDF appris sur toutes les offres et tous les profils : le même poids des mots partout dans l'application."""
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
    except Exception:                    # scikit-learn absent : on se contente des mots communs
        return None
    from gestion_rh.models import JobOffer, StaffProfile
    docs = [offer_text(o) for o in JobOffer.objects.all()]
    docs += [profile_text(p.user) for p in StaffProfile.objects.select_related('user').prefetch_related('experiences')]
    docs = [d for d in docs if tokens(d)] or ['vide']
    vec = TfidfVectorizer(preprocessor=norm, tokenizer=tokens, token_pattern=None, lowercase=False,
                          sublinear_tf=True, min_df=1)
    vec.fit(docs)
    return vec


def similarities(doc, others):
    """Similarité (0 à 1) entre un texte et une liste de textes, et les mots communs les plus parlants."""
    vec = _vectorizer(_corpus_key())
    if vec is not None:
        mat = vec.transform([doc] + list(others))
        sims = (mat[1:] @ mat[0].T).toarray().ravel()
        vocab = vec.get_feature_names_out()
        base = mat[0].toarray().ravel()
        shared = []
        for i in range(len(others)):
            row = mat[i + 1].toarray().ravel() * base
            top = row.argsort()[::-1][:4]
            shared.append([vocab[j] for j in top if row[j] > 0])
        return [float(s) for s in sims], shared
    a = set(tokens(doc))
    out, shared = [], []
    for o in others:
        b = set(tokens(o))
        out.append(len(a & b) / len(a | b) * 2 if a and b else 0.0)      # Jaccard, à la même échelle
        shared.append(sorted(a & b)[:4])
    return out, shared


# ------------------------------------------------------------------ critères
def _coords_of_city(city):
    c = norm(city)
    if c in CITY_COORDS:
        return CITY_COORDS[c]
    for name, xy in CITY_COORDS.items():         # « Hammamet Nord », « Djerba Midoun »…
        if name in c or (c and c in name):
            return xy
    return None


def _hotel_coords(hotel):
    if hotel.latitude is not None and hotel.longitude is not None:
        return float(hotel.latitude), float(hotel.longitude)
    return _coords_of_city(hotel.city)


def distance_km(a, b):
    (la1, lo1), (la2, lo2) = a, b
    p1, p2, dl, dn = math.radians(la1), math.radians(la2), math.radians(la2 - la1), math.radians(lo2 - lo1)
    h = math.sin(dl / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dn / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _required_years(offer):
    m = re.search(r'(\d+)\s*an', norm(offer.requirements) + ' ' + norm(offer.description))
    return int(m.group(1)) if m and 0 < int(m.group(1)) < 30 else None


def _score(user, offer, text_sim, shared, today):
    p = getattr(user, 'staff_profile', None)
    parts = {}
    # texte
    t = min(1.0, text_sim / TEXT_FULL_AT)
    parts['text'] = (t, f'Mots en commun : {", ".join(shared)}' if shared else 'Peu de mots en commun avec l\'offre')
    # expérience
    years = p.years_experience if p else 0
    req = _required_years(offer)
    if req:
        parts['experience'] = (min(1.0, years / req), f'{years} an{"s" if years > 1 else ""} (l\'offre en demande {req})')
    else:
        parts['experience'] = (min(1.0, years / 5), f'{years} an{"s" if years > 1 else ""} d\'expérience')
    # distance
    here, there = (_coords_of_city(p.city) if p and p.city else None), _hotel_coords(offer.hotel)
    mobile = bool(p and p.mobile)
    if here and there:
        km = distance_km(here, there)
        s = 1.0 if km <= NEAR_KM else max(0.0, 1 - (km - NEAR_KM) / (FAR_KM - NEAR_KM))
        detail = f'{p.city} : {round(km)} km de l\'hôtel' if km > NEAR_KM else f'Habite à {p.city}, tout près'
        if mobile and s < .7:
            s, detail = .7, detail + ', accepte de déménager'
    else:
        s, detail = (.7, 'Accepte de déménager') if mobile else (.3, 'Ville inconnue')
    parts['location'] = (s, detail)
    # disponibilité
    start = offer.start_date or today + timedelta(days=14)
    avail = (p.available_from if p and p.available_from else today)
    late = (avail - start).days
    parts['availability'] = ((1.0, 'Disponible à la prise de poste') if late <= 0
                             else (max(0.0, 1 - late / 60), f'Disponible {late} jours après la prise de poste'))
    # salaire
    wish = p.desired_salary if p else None
    if not wish:
        parts['salary'] = (.7, 'Salaire souhaité non précisé')
    elif offer.salary_max is None or wish <= offer.salary_max:
        parts['salary'] = (1.0, f'Souhaite {int(wish)} TND, dans la fourchette')
    else:
        over = float((wish - offer.salary_max) / offer.salary_max)
        parts['salary'] = (max(0.0, 1 - 2 * over), f'Souhaite {int(wish)} TND, au-dessus de l\'offre ({int(offer.salary_max)})')
    # profil
    comp = p.completeness() if p else 0
    parts['profile'] = (comp / 100, f'Profil rempli à {comp} %' + (', CV joint' if p and p.cv else ''))
    out = Match(shared=shared)
    for key, label, weight in CRITERIA:
        s, detail = parts[key]
        out.parts.append({'key': key, 'label': label, 'points': round(s * weight, 1), 'max': weight, 'detail': detail})
    out.score = round(sum(x['points'] for x in out.parts))
    return out


def _prefetch(users):
    from django.db.models import prefetch_related_objects
    users = list(users)
    prefetch_related_objects(users, 'staff_profile__experiences')
    return users


def rank_candidates(offer, candidates, today=None):
    """[(candidat, Match)] du plus au moins compatible ; ceux d'un autre métier sont écartés."""
    today = today or timezone.localdate()
    people = [u for u in _prefetch(candidates) if u.role == offer.role]
    if not people:
        return []
    sims, shared = similarities(offer_text(offer), [profile_text(u) for u in people])
    ranked = [(u, _score(u, offer, s, sh, today)) for u, s, sh in zip(people, sims, shared)]
    return sorted(ranked, key=lambda x: -x[1].score)


def rank_offers(user, offers, today=None):
    """[(offre, Match)] pour un professionnel : les offres de son métier, de la plus à la moins compatible."""
    today = today or timezone.localdate()
    offers = [o for o in offers if o.role == user.role]
    if not offers:
        return []
    user = _prefetch([user])[0]
    sims, shared = similarities(profile_text(user), [offer_text(o) for o in offers])
    ranked = [(o, _score(user, o, s, sh, today)) for o, s, sh in zip(offers, sims, shared)]
    return sorted(ranked, key=lambda x: -x[1].score)


def match(user, offer, today=None):
    if user.role != offer.role:
        return Match(eligible=False)
    found = rank_candidates(offer, [user], today)
    return found[0][1] if found else Match(eligible=False)


def recommended_for(offer, limit=5, today=None):
    """Les demandeurs d'emploi du métier de l'offre qui n'y ont pas encore postulé, les plus compatibles d'abord."""
    from gestion_rh import recruitment as R
    pool = (R.job_seekers().filter(role=offer.role).exclude(applications__offer=offer)
            .exclude(job_proposals__hotel=offer.hotel, job_proposals__status='pending')
            .select_related('staff_profile'))
    return rank_candidates(offer, pool, today)[:limit]
