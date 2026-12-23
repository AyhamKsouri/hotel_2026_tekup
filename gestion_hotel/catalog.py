"""Listes fermées partagées par les modèles, les formulaires et les pages :
équipements d'un hôtel, équipements d'une chambre, lits, vues, formules de repas, types d'événement.

Une liste fermée (plutôt qu'un texte libre) permet d'afficher une icône, de filtrer les hôtels
(« avec piscine ») et d'éviter « Wifi », « WIFI », « wi-fi gratuit » pour la même chose.
"""

# ---------------------------------------------------------------- équipements de l'hôtel
# clé : (libellé, pluriel, icône Bootstrap Icons, se compte ?)
AMENITIES = {
    'wifi': ('Wi-Fi', 'Wi-Fi', 'bi-wifi', False),
    'pool': ('Piscine', 'piscines', 'bi-water', True),
    'indoor_pool': ('Piscine couverte', 'piscines couvertes', 'bi-droplet-half', True),
    'beach': ('Plage privée', 'plages privées', 'bi-umbrella', False),
    'spa': ('Spa', 'spas', 'bi-flower1', False),
    'hammam': ('Hammam', 'hammams', 'bi-cloud-haze2', False),
    'restaurant': ('Restaurant', 'restaurants', 'bi-egg-fried', True),
    'bar': ('Bar', 'bars', 'bi-cup-straw', True),
    'gym': ('Salle de sport', 'salles de sport', 'bi-heart-pulse', False),
    'kids_club': ('Club enfants', 'clubs enfants', 'bi-balloon', False),
    'animation': ('Animation et soirées', 'animations', 'bi-music-note-beamed', False),
    'tennis': ('Court de tennis', 'courts de tennis', 'bi-trophy', True),
    'terrace': ('Terrasse panoramique', 'terrasses', 'bi-sunset', False),
    'garden': ('Jardin', 'jardins', 'bi-tree', False),
    'parking': ('Parking', 'parkings', 'bi-p-square', False),
    'shuttle': ('Navette aéroport', 'navettes', 'bi-airplane', False),
    'room_service': ('Service en chambre', 'services en chambre', 'bi-bell', False),
    'aircon': ('Climatisation', 'climatisation', 'bi-snow', False),
    'accessible': ('Accès PMR', 'accès PMR', 'bi-universal-access', False),
    'laundry': ('Blanchisserie', 'blanchisseries', 'bi-basket', False),
    'meeting': ('Salle de conférence', 'salles de conférence', 'bi-briefcase', True),
}
AMENITY_CHOICES = [(k, v[0]) for k, v in AMENITIES.items()]
# les équipements mis en avant sur les cartes d'hôtel et dans les filtres
HEADLINE_AMENITIES = ('pool', 'beach', 'spa', 'wifi', 'kids_club', 'hammam')


def amenity_text(kind, quantity=1):
    """« 2 piscines », « Wi-Fi », « Plage privée »."""
    label, plural, _icon, countable = AMENITIES[kind]
    if countable and quantity and quantity > 1:
        return f'{quantity} {plural}'
    return label


# ---------------------------------------------------------------- chambres
ROOM_FEATURES = {
    'aircon': ('Climatisation', 'bi-snow'),
    'wifi': ('Wi-Fi', 'bi-wifi'),
    'tv': ('Télévision', 'bi-tv'),
    'minibar': ('Minibar', 'bi-cup'),
    'safe': ('Coffre-fort', 'bi-safe2'),
    'balcony': ('Balcon', 'bi-door-open'),
    'terrace': ('Terrasse privée', 'bi-sunset'),
    'bathtub': ('Baignoire', 'bi-droplet'),
    'jacuzzi': ('Jacuzzi', 'bi-water'),
    'desk': ('Bureau', 'bi-lamp'),
    'kettle': ('Bouilloire et thé', 'bi-cup-hot'),
    'living': ('Coin salon', 'bi-house-heart'),
    'crib': ('Lit bébé sur demande', 'bi-balloon'),
}
ROOM_FEATURE_CHOICES = [(k, v[0]) for k, v in ROOM_FEATURES.items()]

BED_CHOICES = [
    ('double', '1 lit double'),
    ('king', '1 grand lit (king size)'),
    ('twin', '2 lits simples'),
    ('double_single', '1 lit double + 1 lit simple'),
    ('two_doubles', '2 lits doubles'),
    ('double_bunk', '1 lit double + lits superposés'),
]
VIEW_CHOICES = [
    ('', 'Sans vue particulière'),
    ('sea', 'Vue mer'),
    ('pool', 'Vue piscine'),
    ('garden', 'Vue jardin'),
    ('city', 'Vue ville'),
    ('oasis', 'Vue oasis'),
    ('patio', 'Vue patio'),
    ('mountain', 'Vue montagne'),
]

# noms affichés des types de chambre
ROOM_TITLES = {'normal': 'Chambre normale', 'vip': 'Chambre VIP', 'couple': 'Chambre couple',
               'family': 'Chambre familiale'}
ROOM_TITLES_PLURAL = {'normal': 'Chambres normales', 'vip': 'Chambres VIP', 'couple': 'Chambres couple',
                      'family': 'Chambres familiales'}

# capacité par défaut d'un type de chambre (avant qu'une fiche ne soit remplie)
DEFAULT_CAPACITY = {'normal': 2, 'vip': 2, 'couple': 2, 'family': 4}

# ---------------------------------------------------------------- formules (repas compris)
BOARD_CHOICES = [
    ('room_only', 'Logement seul'),
    ('breakfast', 'Petit-déjeuner inclus'),
    ('half_board', 'Demi-pension'),
    ('full_board', 'Pension complète'),
    ('all_inclusive', 'All inclusive'),
]
# repas compris par formule : petit-déjeuner, déjeuner, dîner, boissons
BOARD_MEALS = {
    'room_only': (),
    'breakfast': ('Petit-déjeuner',),
    'half_board': ('Petit-déjeuner', 'Dîner'),
    'full_board': ('Petit-déjeuner', 'Déjeuner', 'Dîner'),
    'all_inclusive': ('Petit-déjeuner', 'Déjeuner', 'Dîner', 'Boissons', 'Activités'),
}


def guess_board(name):
    """Formule probable d'après son nom (anciennes formules saisies en texte libre)."""
    n = (name or '').lower()
    if 'all' in n or 'tout compris' in n:
        return 'all_inclusive'
    if 'complète' in n or 'complete' in n:
        return 'full_board'
    if 'demi' in n:
        return 'half_board'
    if 'petit' in n or 'déjeuner' in n or 'breakfast' in n:
        return 'breakfast'
    return 'room_only'


# ---------------------------------------------------------------- événements
EVENT_CATEGORIES = {
    'soiree': ('Soirée', 'bi-moon-stars'),
    'concert': ('Concert', 'bi-music-note-beamed'),
    'gala': ('Dîner de gala', 'bi-stars'),
    'culture': ('Culture et patrimoine', 'bi-bank'),
    'excursion': ('Excursion', 'bi-compass'),
    'sport': ('Sport et bien-être', 'bi-heart-pulse'),
    'enfants': ('Enfants', 'bi-balloon'),
    'gastronomie': ('Gastronomie', 'bi-egg-fried'),
}
EVENT_CATEGORY_CHOICES = [(k, v[0]) for k, v in EVENT_CATEGORIES.items()]
