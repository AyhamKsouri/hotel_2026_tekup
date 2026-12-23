"""Contenu des hôtels de démonstration (fictifs) : textes, chambres, équipements, formules, événements.
Les photos viennent de demo/photos/ (Wikimedia Commons, licences libres, voir demo/photos/CREDITS.md)."""

ALL_FEATURES = ['aircon', 'wifi', 'tv', 'minibar', 'safe']

HOTELS = [
    {
        'slug': 'royal', 'owner': 'gerant', 'name': 'Royal Hammamet Resort', 'stars': 5,
        'city': 'Hammamet', 'country': 'Tunisie', 'address': 'Zone touristique Yasmine Hammamet',
        'phone': '+21672240100', 'check_in': (15, 0), 'check_out': (12, 0),
        'description': (
            "Un grand resort les pieds dans l'eau, au cœur de Yasmine Hammamet. Trois piscines dont une à "
            "débordement face à la mer, une plage privée avec transats et parasols de paille, un spa avec hammam "
            "traditionnel et un club enfants ouvert toute la journée.\n\n"
            "Les 300 chambres donnent sur les jardins, la piscine ou la mer. Le soir, place aux dîners à thème, "
            "aux soirées malouf et aux spectacles. La médina et la marina de Yasmine sont à dix minutes à pied."),
        'gallery': ['royal-pool', 'royal-beach', 'royal-infinity-pool', 'royal-buffet', 'royal-spa',
                    'royal-promenade'],
        'rooms': {
            'normal': (120, 220, 'room-standard', 2, 26, 'double', 'garden', ALL_FEATURES + ['balcony'],
                       "Chambre lumineuse avec balcon sur les jardins, idéale pour deux."),
            'vip': (60, 480, 'room-suite', 2, 48, 'king', 'sea', ALL_FEATURES + ['living', 'bathtub', 'terrace'],
                    "Suite face à la mer : grand lit, coin salon, baignoire et terrasse privée."),
            'couple': (40, 360, 'room-couple-villa', 2, 38, 'king', 'pool', ALL_FEATURES + ['jacuzzi', 'terrace'],
                       "Pavillon au calme près de la piscine, avec jacuzzi : pensé pour les couples."),
            'family': (80, 390, 'room-family', 4, 44, 'double_bunk', 'pool', ALL_FEATURES + ['crib', 'balcony'],
                       "Deux espaces séparés, un lit double et des lits superposés pour les enfants."),
        },
        'amenities': [('pool', 3, True, 'dont une à débordement'), ('beach', 1, True, 'transats et parasols'),
                      ('spa', 1, False, 'soins et massages'), ('hammam', 1, True, ''), ('restaurant', 4, True, ''),
                      ('bar', 2, True, ''), ('gym', 1, True, '7 h – 21 h'), ('kids_club', 1, True, 'de 4 à 12 ans'),
                      ('animation', 1, True, 'soirées chaque jour'), ('tennis', 2, True, ''), ('wifi', 1, True, ''),
                      ('parking', 1, True, ''), ('aircon', 1, True, ''), ('room_service', 1, False, '24 h / 24'),
                      ('accessible', 1, True, ''), ('meeting', 2, False, '')],
        'plans': [('Petit-déjeuner inclus', 'breakfast', 'Buffet du matin compris', 0),
                  ('Demi-pension', 'half_board', 'Petit-déjeuner et dîner buffet', 45),
                  ('All inclusive', 'all_inclusive', 'Repas, boissons et activités', 110)],
        'services': [('Spa : accès et massage', 90, 'person'), ('Navette aéroport Enfidha', 60, 'stay'),
                     ('Dîner gastronomique', 75, 'person')],
        'events': [('Soirée malouf au bord de la piscine', 'concert', 3, (21, 0), 'Piscine principale', 150, 0,
                    'event-oud-concert', "L'orchestre de la maison joue le malouf, la musique andalouse de Tunisie, "
                                         "sous les étoiles. Thé à la menthe offert."),
                   ('Dîner de gala du Nouvel An', 'gala', 8, (20, 30), 'Salle Carthage', 220, 180, 'event-gala-hall',
                    "Menu en sept services, orchestre et feu d'artifice sur la plage à minuit. Tenue de soirée."),
                   ('Après-midi magie au club enfants', 'enfants', 5, (15, 0), 'Mini-club', 40, 0,
                    'event-kids-party', "Magicien, ateliers et goûter pour les 4 – 12 ans.")],
        'staff': {'rh': 1, 'receptionist': 4, 'chef': 2, 'cleaner': 8}, 'occupancy': 0.8,
    },
    {
        'slug': 'djerba', 'owner': 'gerant', 'name': 'Djerba Lagoon Club', 'stars': 4,
        'city': 'Midoun, Djerba', 'country': 'Tunisie', 'address': 'Route touristique de Sidi Mahrez',
        'phone': '+21675730200', 'check_in': (14, 0), 'check_out': (11, 0),
        'description': (
            "Architecture blanche à coupoles, jardins de palmiers et plage de sable fin : le Djerba Lagoon Club "
            "est un club familial tout compris. Balades à dos de dromadaire sur la plage au coucher du soleil, "
            "sports nautiques et soirées sous les lanternes.\n\n"
            "Houmt Souk et ses marchés sont à vingt minutes, la synagogue de la Ghriba à trente."),
        'gallery': ['djerba-pool', 'djerba-facade', 'djerba-beach-sunset', 'djerba-camels', 'djerba-garden',
                    'djerba-night-beach'],
        'rooms': {
            'normal': (60, 190, 'room-towel-swans', 2, 24, 'double', 'garden', ALL_FEATURES,
                       "Chambre simple et fraîche, à deux pas de la piscine."),
            'vip': (15, 390, 'room-suite', 2, 45, 'king', 'sea', ALL_FEATURES + ['living', 'terrace'],
                    "Suite vue mer avec terrasse et salon."),
            'couple': (15, 290, 'room-couple-villa', 2, 34, 'king', 'pool', ALL_FEATURES + ['jacuzzi'],
                       "Bungalow romantique entre palmiers et piscine."),
            'family': (30, 330, 'room-family', 5, 46, 'double_bunk', 'garden', ALL_FEATURES + ['crib'],
                       "Grande chambre pour la famille, avec lits superposés."),
        },
        'amenities': [('pool', 2, True, ''), ('beach', 1, True, ''), ('restaurant', 2, True, ''), ('bar', 1, True, ''),
                      ('kids_club', 1, True, ''), ('animation', 1, True, ''), ('spa', 1, False, ''),
                      ('wifi', 1, True, 'dans les espaces communs'), ('parking', 1, True, ''), ('aircon', 1, True, ''),
                      ('garden', 1, True, '')],
        'plans': [('All inclusive', 'all_inclusive', 'Tout compris : repas, boissons, activités', 0),
                  ('Demi-pension', 'half_board', 'Petit-déjeuner et dîner', 0)],
        'services': [('Excursion à Houmt Souk', 35, 'person'), ('Navette aéroport Djerba', 40, 'stay')],
        'events': [('Balade à dos de dromadaire au coucher du soleil', 'excursion', 4, (17, 0), 'Plage de l\'hôtel',
                    20, 45, 'event-camel-ride', "Une heure le long de la plage quand le soleil se couche."),
                   ('Nuit des lanternes', 'soiree', 10, (21, 0), 'Jardin des palmiers', 120, 0, 'event-lanterns',
                    "Dîner tunisien sous des centaines de lanternes, musique et danse.")],
        'staff': {'rh': 1, 'receptionist': 2, 'chef': 1, 'cleaner': 3}, 'occupancy': 0.7,
    },
    {
        'slug': 'tozeur', 'owner': 'gerant', 'name': 'Ksar Tozeur Oasis', 'stars': 4,
        'city': 'Tozeur', 'country': 'Tunisie', 'address': 'Zone touristique, route de Nefta',
        'phone': '+21676452300', 'check_in': (14, 0), 'check_out': (12, 0),
        'description': (
            "Un ksar en briques ocre au bord de la palmeraie de Tozeur. Patios ombragés, piscine entourée de "
            "palmiers et terrasses d'où l'on voit le désert.\n\n"
            "Point de départ idéal pour les oasis de montagne de Chebika et Tamerza, le Chott el-Jérid et les "
            "décors de cinéma d'Ong Jemel."),
        'gallery': ['tozeur-ksar', 'tozeur-pool', 'tozeur-oasis', 'tozeur-palms'],
        'rooms': {
            'normal': (34, 170, 'room-twin-arches', 2, 25, 'twin', 'patio', ALL_FEATURES,
                       "Chambre aux voûtes de brique, fraîche en été."),
            'vip': (10, 340, 'room-spacious', 2, 42, 'king', 'oasis', ALL_FEATURES + ['living', 'terrace'],
                    "Suite avec terrasse sur la palmeraie."),
            'family': (16, 280, 'room-family', 4, 40, 'two_doubles', 'garden', ALL_FEATURES,
                       "Deux lits doubles, pour les familles."),
        },
        'amenities': [('pool', 1, True, 'entourée de palmiers'), ('restaurant', 1, True, ''), ('bar', 1, True, ''),
                      ('hammam', 1, True, ''), ('terrace', 1, True, 'vue sur le désert'), ('garden', 1, True, ''),
                      ('wifi', 1, True, ''), ('parking', 1, True, ''), ('aircon', 1, True, '')],
        'plans': [('Logement seul', 'room_only', 'Chambre uniquement', 0),
                  ('Petit-déjeuner inclus', 'breakfast', 'Petit-déjeuner servi au patio', 15),
                  ('Demi-pension', 'half_board', 'Petit-déjeuner et dîner', 40)],
        'services': [('Excursion 4x4 aux oasis de montagne', 95, 'person'), ('Location de vélo', 15, 'night')],
        'events': [('Excursion à Chebika et Tamerza', 'excursion', 6, (8, 0), 'Départ du hall', 30, 95,
                    'tozeur-oasis', "Journée en 4x4 dans les oasis de montagne, déjeuner compris."),
                   ('Concert d\'oud sous les palmiers', 'concert', 12, (20, 0), 'Jardin', 80, 30, 'event-oud-garden',
                    "Récital d'oud et chants du Sud, dans le jardin du ksar.")],
        'staff': {'rh': 1, 'receptionist': 2, 'chef': 1, 'cleaner': 2}, 'occupancy': 0.55,
    },
    {
        'slug': 'medina', 'owner': 'leila', 'name': 'Dar El Medina', 'stars': 4,
        'city': 'Tunis', 'country': 'Tunisie', 'address': 'Rue du Pacha, Médina de Tunis',
        'phone': '+21671560400', 'check_in': (14, 0), 'check_out': (12, 0),
        'description': (
            "Une ancienne maison de notable de la médina de Tunis, restaurée avec ses colonnes de marbre, ses "
            "faïences et son patio. Dix-huit chambres seulement, un hammam privé et une terrasse sur les toits "
            "avec vue sur la Zitouna.\n\n"
            "Les souks, le musée du Bardo et la place de la Kasbah se visitent à pied."),
        'gallery': ['dar-patio', 'dar-arches', 'dar-hammam', 'room-stone'],
        'rooms': {
            'normal': (8, 210, 'room-twin-arches', 2, 22, 'twin', 'patio', ['aircon', 'wifi', 'kettle'],
                       "Chambre traditionnelle donnant sur le patio."),
            'vip': (4, 420, 'room-spacious', 2, 40, 'king', 'city', ['aircon', 'wifi', 'tv', 'living', 'bathtub'],
                    "Ancienne salle d'apparat, plafonds peints et vue sur les toits."),
            'couple': (6, 300, 'room-stone', 2, 28, 'king', 'patio', ['aircon', 'wifi', 'kettle', 'bathtub'],
                       "Murs de pierre, douche à l'italienne et calme absolu."),
        },
        'amenities': [('hammam', 1, True, 'privatisable'), ('terrace', 1, True, 'sur les toits'),
                      ('restaurant', 1, True, 'cuisine tunisoise'), ('wifi', 1, True, ''), ('aircon', 1, True, ''),
                      ('laundry', 1, False, '')],
        'plans': [('Petit-déjeuner inclus', 'breakfast', 'Petit-déjeuner tunisois sur la terrasse', 0),
                  ('Demi-pension', 'half_board', 'Petit-déjeuner et dîner au patio', 55)],
        'services': [('Visite guidée des souks', 35, 'person'), ('Transfert aéroport Tunis-Carthage', 30, 'stay')],
        'events': [('Visite guidée de la médina', 'culture', 3, (10, 0), 'Départ du patio', 15, 35, 'dar-arches',
                    "Deux heures dans les souks et les palais avec un guide de la médina."),
                   ('Dîner malouf au patio', 'concert', 7, (20, 0), 'Patio', 40, 70, 'event-oud-concert',
                    "Dîner tunisois et musique andalouse, comme dans les maisons d'autrefois.")],
        'staff': {'rh': 1, 'receptionist': 2, 'chef': 1, 'cleaner': 2}, 'occupancy': 0.75,
    },
    {
        'slug': 'sbs', 'owner': 'leila', 'name': 'Villa Sidi Bou Blue', 'stars': 5,
        'city': 'Sidi Bou Saïd', 'country': 'Tunisie', 'address': 'Rue Hédi Zarrouk, Sidi Bou Saïd',
        'phone': '+21671740500', 'check_in': (14, 0), 'check_out': (12, 0),
        'description': (
            "Murs blancs, portes et moucharabiehs bleus, bougainvilliers : une villa-hôtel au sommet du village "
            "de Sidi Bou Saïd, face au golfe de Tunis. Piscine à débordement, terrasse au coucher du soleil et "
            "quarante chambres seulement.\n\n"
            "Carthage et ses thermes sont à quinze minutes, La Marsa et ses plages à dix."),
        'gallery': ['sbs-blue-door', 'sbs-terrace', 'sbs-pool', 'sbs-balconies', 'sbs-sea-house'],
        'rooms': {
            'normal': (20, 320, 'room-stone', 2, 26, 'double', 'city', ALL_FEATURES,
                       "Chambre blanche et bleue sur les ruelles du village."),
            'vip': (8, 690, 'room-suite', 2, 55, 'king', 'sea', ALL_FEATURES + ['living', 'bathtub', 'terrace'],
                    "Suite avec terrasse privée sur le golfe de Tunis."),
            'couple': (12, 480, 'room-couple-villa', 2, 36, 'king', 'sea', ALL_FEATURES + ['jacuzzi', 'balcony'],
                       "Chambre romantique avec jacuzzi et balcon vue mer."),
        },
        'amenities': [('pool', 1, True, 'à débordement'), ('terrace', 1, True, 'coucher de soleil'),
                      ('spa', 1, False, ''), ('restaurant', 1, True, ''), ('bar', 1, True, ''), ('wifi', 1, True, ''),
                      ('room_service', 1, False, ''), ('aircon', 1, True, ''), ('shuttle', 1, False, '')],
        'plans': [('Petit-déjeuner inclus', 'breakfast', 'Petit-déjeuner en terrasse', 0),
                  ('Demi-pension', 'half_board', 'Dîner de saison au restaurant', 85)],
        'services': [('Massage sur la terrasse', 120, 'person'), ('Visite de Carthage', 50, 'person')],
        'events': [('Coucher de soleil sur la baie', 'soiree', 2, (18, 0), 'Terrasse panoramique', 60, 25,
                    'event-sunset', "Thé aux pignons et pâtisseries pendant que le soleil se couche sur le golfe."),
                   ('Atelier cuisine tunisienne', 'gastronomie', 9, (10, 0), 'Cuisine du chef', 12, 60, 'dish-couscous',
                    "Préparez un couscous et des bricks avec le chef, puis déjeunez ensemble.")],
        'staff': {'rh': 1, 'receptionist': 2, 'chef': 1, 'cleaner': 2}, 'occupancy': 0.65,
    },
    {
        'slug': 'tabarka', 'owner': 'leila', 'name': 'Tabarka Corail & Pins', 'stars': 3,
        'city': 'Tabarka', 'country': 'Tunisie', 'address': 'Route touristique de Tabarka',
        'phone': '+21678670600', 'check_in': (14, 0), 'check_out': (11, 0),
        'description': (
            "Entre forêt de pins et Méditerranée, au pied du fort génois. Un hôtel simple et chaleureux pour "
            "les amateurs de plongée sur le corail, de randonnée et de golf.\n\n"
            "Le port de pêche et ses restaurants de poisson sont à cinq minutes."),
        'gallery': ['tabarka-bay', 'tabarka-pool', 'tabarka-harbour', 'tabarka-restaurant'],
        'rooms': {
            'normal': (50, 140, 'room-standard', 2, 22, 'double', 'garden', ['aircon', 'wifi', 'tv'],
                       "Chambre confortable dans la pinède."),
            'couple': (10, 190, 'room-towel-swans', 2, 26, 'double', 'sea', ['aircon', 'wifi', 'tv', 'balcony'],
                       "Chambre avec balcon et vue sur la mer."),
            'family': (20, 230, 'room-family', 4, 36, 'double_bunk', 'garden', ['aircon', 'wifi', 'tv', 'crib'],
                       "Chambre familiale avec lits superposés."),
        },
        'amenities': [('pool', 1, True, ''), ('restaurant', 1, True, 'poisson du port'), ('garden', 1, True, ''),
                      ('wifi', 1, True, ''), ('parking', 1, True, ''), ('aircon', 1, True, '')],
        'plans': [('Logement seul', 'room_only', 'Chambre uniquement', 0),
                  ('Demi-pension', 'half_board', 'Petit-déjeuner et dîner', 35)],
        'services': [('Baptême de plongée', 120, 'person'), ('Green fee golf', 80, 'person')],
        'events': [('Plongée découverte du corail', 'sport', 5, (9, 0), 'Port de Tabarka', 10, 120,
                    'tabarka-harbour', "Baptême de plongée encadré par un moniteur, matériel compris."),
                   ('Soirée poisson grillé', 'gastronomie', 11, (20, 0), 'Restaurant', 60, 55, 'dish-fish',
                    "La pêche du jour grillée au feu de bois, salade méchouia et dessert.")],
        # pas encore de RH : la propriétaire en recrute un (démo du recrutement)
        'staff': {'receptionist': 2, 'chef': 1, 'cleaner': 2}, 'occupancy': 0.45,
    },
    {
        'slug': 'monastir', 'owner': 'leila', 'name': 'Monastir Marina Suites', 'stars': 4,
        'city': 'Monastir', 'country': 'Tunisie', 'address': 'Cap Marina, Monastir',
        'phone': '+21673460700', 'check_in': (14, 0), 'check_out': (12, 0),
        'description': (
            "Un hôtel moderne sur la marina de Monastir, à côté du ribat et de la plage de la corniche. "
            "Grandes suites lumineuses, salon cosy et restaurant de cuisine méditerranéenne.\n\n"
            "L'aéroport Habib-Bourguiba est à dix minutes : idéal pour un week-end ou un séminaire."),
        'gallery': ['monastir-hotel', 'monastir-marina', 'monastir-panorama', 'monastir-lounge', 'monastir-restaurant'],
        'rooms': {
            'normal': (30, 200, 'room-standard', 2, 25, 'double', 'city', ALL_FEATURES + ['desk'],
                       "Chambre moderne avec bureau, pour les séjours d'affaires."),
            'vip': (10, 420, 'room-suite', 2, 50, 'king', 'sea', ALL_FEATURES + ['living', 'bathtub', 'desk'],
                    "Suite vue marina avec salon."),
            'couple': (10, 290, 'room-spacious', 2, 32, 'king', 'sea', ALL_FEATURES + ['balcony'],
                       "Chambre spacieuse avec balcon sur la mer."),
            'family': (10, 320, 'room-family', 4, 42, 'two_doubles', 'city', ALL_FEATURES + ['crib'],
                       "Deux lits doubles, pour toute la famille."),
        },
        'amenities': [('beach', 1, False, 'plage publique à 100 m'), ('restaurant', 1, True, ''), ('bar', 1, True, ''),
                      ('gym', 1, True, ''), ('meeting', 3, False, 'jusqu\'à 150 personnes'), ('wifi', 1, True, ''),
                      ('parking', 1, False, ''), ('shuttle', 1, False, 'aéroport à 10 min'), ('aircon', 1, True, '')],
        'plans': [('Logement seul', 'room_only', 'Chambre uniquement', 0),
                  ('Petit-déjeuner inclus', 'breakfast', 'Buffet du matin', 20)],
        'services': [('Navette aéroport Monastir', 25, 'stay'), ('Location de salle (demi-journée)', 400, 'stay')],
        'events': [('Gala de fin d\'année', 'gala', 8, (20, 0), 'Salon Ribat', 150, 150, 'event-gala-hall',
                    "Dîner de gala, orchestre et soirée dansante jusqu'au bout de la nuit."),
                   ('Croisière dans la marina', 'excursion', 6, (16, 0), 'Ponton de la marina', 25, 40,
                    'monastir-marina', "Une heure en bateau le long de la côte, jusqu'aux îles Kuriat au loin.")],
        'staff': {'rh': 1, 'receptionist': 2, 'chef': 1, 'cleaner': 2}, 'occupancy': 0.6,
    },
]

# compléments pour les hôtels déjà présents dans la base de démo
EXISTING = {
    'Sea Palace': {
        'amenities': [('pool', 2, True, ''), ('beach', 1, True, ''), ('restaurant', 2, True, ''), ('bar', 1, True, ''),
                      ('spa', 1, False, ''), ('kids_club', 1, True, ''), ('wifi', 1, True, ''), ('parking', 1, True, ''),
                      ('aircon', 1, True, '')],
        'events': [('Soirée cinéma en plein air', 'soiree', 4, (21, 0), 'Pelouse de la piscine', 80, 0, 'event-sunset',
                    "Projection sous les étoiles, transats et pop-corn offerts.")],
    },
    'Mountain Lodge': {
        'amenities': [('restaurant', 1, True, ''), ('garden', 1, True, ''), ('terrace', 1, True, ''),
                      ('wifi', 1, True, ''), ('parking', 1, True, '')],
        'events': [],
    },
}

FIRST_NAMES = ['Ahmed', 'Mohamed', 'Youssef', 'Amine', 'Karim', 'Sami', 'Walid', 'Nizar', 'Hatem', 'Bilel', 'Anis',
               'Mehdi', 'Skander', 'Aziz', 'Rami', 'Hamza', 'Firas', 'Omar', 'Slim', 'Fares', 'Amira', 'Sarra', 'Ines',
               'Meriem', 'Nour', 'Yasmine', 'Rania', 'Mouna', 'Salma', 'Hela', 'Asma', 'Emna', 'Olfa', 'Sonia', 'Leila',
               'Rim', 'Khadija', 'Fatma', 'Wafa', 'Hiba', 'Lina', 'Dorra', 'Marwa', 'Imen', 'Syrine', 'Nadia']
LAST_NAMES = ['Ben Salah', 'Trabelsi', 'Gharbi', 'Ben Ali', 'Jaziri', 'Hammami', 'Mejri', 'Bouazizi', 'Chaabane',
              'Ayari', 'Saidi', 'Dridi', 'Mansour', 'Khelifi', 'Zouari', 'Belhadj', 'Ferchichi', 'Jebali', 'Haddad',
              'Kammoun', 'Masmoudi', 'Ben Amor', 'Sfaxi', 'Riahi', 'Baccouche', 'Toumi', 'Ghannouchi', 'Ben Youssef',
              'Labidi', 'Hajji', 'Karoui', 'Nasri', 'Ouertani', 'Chebbi', 'Ben Romdhane', 'Zarrouk']

POSITIONS = {
    'rh': [('Responsable des ressources humaines', 2300)],
    'receptionist': [('Chef de réception', 1650), ('Réceptionniste', 1250), ('Réceptionniste de nuit', 1320)],
    'chef': [('Chef de cuisine', 2400), ('Second de cuisine', 1600)],
    'cleaner': [('Gouvernante', 1150), ('Femme de chambre', 880), ('Valet de chambre', 880)],
}

DISHES = {
    'entree': [('Brik à l\'œuf', 'Feuille de malsouka croustillante, œuf coulant, thon et câpres'),
               ('Salade méchouia', 'Poivrons et tomates grillés au feu de bois, huile d\'olive'),
               ('Chorba frik', 'Soupe de blé vert à l\'agneau et à la coriandre'),
               ('Salade tunisienne', 'Tomates, concombres, oignons, thon et œuf'),
               ('Ojja merguez', 'Œufs pochés dans une sauce tomate pimentée'),
               ('Lablabi', 'Pois chiches, cumin, harissa et pain rassis')],
    'plat': [('Couscous au poisson', 'Semoule fine, mérou et légumes du marché'),
             ('Couscous à l\'agneau', 'Agneau, pois chiches, courge et carottes'),
             ('Kafteji', 'Légumes frits hachés, œuf et piment'),
             ('Mloukhia', 'Ragoût de bœuf à la corète, mijoté sept heures'),
             ('Dorade grillée', 'Dorade du jour, riz safrané et salade'),
             ('Tajine malsouka', 'Tajine tunisien au poulet et au fromage'),
             ('Makrouna arbi', 'Pâtes à la sauce tomate épicée et à l\'agneau'),
             ('Riz djerbien', 'Riz cuit à la vapeur avec légumes, foie et épinards')],
    'dessert': [('Bouza', 'Crème de sorgho aux noisettes'), ('Assida zgougou', 'Crème de pignons d\'Alep'),
                ('Makroudh', 'Gâteau de semoule aux dattes et au miel'), ('Bambalouni', 'Beignet sucré de Sidi Bou Saïd'),
                ('Salade d\'oranges', 'Oranges maltaises à la fleur d\'oranger')],
    'boisson': [('Thé à la menthe aux pignons', ''), ('Citronnade', 'Citrons pressés et menthe fraîche'),
                ('Jus d\'orange pressée', ''), ('Café turc', '')],
}

STOCK = [('Tomates', 'legumes', 'kg', 40, 15), ('Poivrons', 'legumes', 'kg', 8, 10), ('Oignons', 'legumes', 'kg', 25, 10),
         ('Pommes de terre', 'legumes', 'kg', 60, 20), ('Citrons', 'fruits', 'kg', 12, 5),
         ('Oranges maltaises', 'fruits', 'kg', 4, 10), ('Dattes deglet nour', 'fruits', 'kg', 9, 3),
         ('Épaule d\'agneau', 'viande', 'kg', 18, 10), ('Poulet', 'viande', 'kg', 6, 12), ('Merguez', 'viande', 'kg', 7, 4),
         ('Dorade', 'poisson', 'kg', 3, 8), ('Crevettes', 'poisson', 'kg', 5, 3), ('Œufs', 'laitier', 'piece', 300, 120),
         ('Lait', 'laitier', 'l', 30, 20), ('Semoule fine', 'epicerie', 'kg', 45, 15),
         ('Huile d\'olive', 'epicerie', 'l', 9, 12), ('Harissa', 'epicerie', 'kg', 4, 2),
         ('Pois chiches', 'epicerie', 'kg', 14, 5), ('Eau minérale', 'boissons', 'l', 220, 100),
         ('Pain tabouna', 'pain', 'piece', 40, 60)]


# ---------------------------------------------------------------- recrutement (démo)
# demandeurs d'emploi fixes : (e-mail, métier, prénom, nom, titre, ville, années, langues, compétences)
SEEKERS = [
    ('chef.libre@pro.tn', 'chef', 'Yassine', 'Mabrouk', 'Chef de partie, cuisine tunisienne et méditerranéenne',
     'Nabeul', 7, 'arabe, français, italien', 'couscous, poissons, pâtisserie orientale, HACCP'),
    ('reception.libre@pro.tn', 'receptionist', 'Ines', 'Kefi', 'Réceptionniste trilingue, hôtels 4 et 5 étoiles',
     'Hammamet', 4, 'arabe, français, anglais, allemand', 'Opera PMS, accueil VIP, check-in rapide'),
    ('menage.libre@pro.tn', 'cleaner', 'Mounira', 'Selmi', 'Femme de chambre, 6 saisons en resort', 'Sousse', 6,
     'arabe, français', 'chambres VIP, blanchisserie, contrôle qualité'),
    ('rh.libre@pro.tn', 'rh', 'Hichem', 'Bouslama', 'Responsable RH, paie et recrutement en hôtellerie', 'Tunis', 9,
     'arabe, français, anglais', 'paie, CNSS, droit du travail, recrutement saisonnier'),
]
SEEKER_TITLES = {
    'receptionist': ['Réceptionniste de nuit', 'Agent de réception', 'Concierge', 'Réceptionniste débutante'],
    'chef': ['Commis de cuisine', 'Cuisinier polyvalent', 'Pâtissier', 'Second de cuisine'],
    'cleaner': ['Valet de chambre', 'Femme de chambre', 'Gouvernante adjointe', 'Agent de lingerie'],
    'rh': ['Assistante RH', 'Chargé de recrutement'],
}
CITIES = ['Tunis', 'Sousse', 'Hammamet', 'Nabeul', 'Monastir', 'Djerba', 'Sfax', 'Bizerte', 'Kairouan', 'Tozeur']
# offres : (hôtel, qui publie, métier, intitulé, contrat, salaire min, max, postes, jours avant prise de poste,
#           description, profil)
OFFERS = [
    ('Royal Hammamet Resort', 'rh', 'receptionist', 'Réceptionniste de nuit', 'cdi', 1200, 1400, 2, 21,
     "Accueil des arrivées tardives, check-in et check-out, audit de nuit et clôture de caisse. 6 nuits sur 7 "
     "en rotation, logement possible.", "Expérience en réception, anglais courant, une troisième langue appréciée."),
    ('Royal Hammamet Resort', 'rh', 'cleaner', 'Valet ou femme de chambre (saison d\'été)', 'saison', 850, 950, 3, 30,
     "Entretien des chambres et des suites, réassort, signalement des pannes. Contrat d'avril à octobre, "
     "nourri et logé.", "Rigueur, discrétion, une première saison en hôtel est un plus."),
    ('Djerba Lagoon Club', 'rh', 'chef', 'Chef de partie (chaud)', 'cdi', 1500, 1800, 1, 15,
     "Responsable du poste chaud au restaurant buffet (600 couverts), encadrement de deux commis.",
     "3 ans d'expérience minimum, connaissance des normes HACCP."),
    ('Monastir Marina Suites', 'rh', 'chef', 'Commis de cuisine', 'cdd', 950, 1050, 1, 10,
     "Préparations froides, mise en place, plonge en appoint. CDD de 6 mois renouvelable.",
     "Débutant accepté, motivation et ponctualité."),
    ('Tabarka Corail & Pins', 'owner', 'rh', 'Responsable des ressources humaines', 'cdi', 1900, 2300, 1, 20,
     "Création du service RH de l'hôtel : recrutement de l'équipe, contrats, paie, congés, relations avec la CNSS.",
     "5 ans d'expérience en RH, idéalement en hôtellerie ; maîtrise de la paie tunisienne."),
]
PENDING_HOTEL = {
    'owner': ('proprio@service.com', 'Sami', 'Ben Youssef'),
    'name': 'Hôtel Les Jasmins', 'stars': 3, 'city': 'Nabeul', 'country': 'Tunisie',
    'address': 'Avenue Habib Bourguiba, Nabeul', 'phone': '+21672285500', 'lat': '36.452300', 'lon': '10.735800',
    'description': ("Un hôtel familial de 26 chambres à cinq minutes de la plage de Nabeul et du marché de la poterie. "
                    "Piscine, jardin d'orangers, petit-déjeuner maison avec les confitures de la propriétaire."),
    'gallery': ['royal-promenade', 'sbs-sea-house', 'tozeur-pool'],
    'rooms': {'normal': (20, 130, 'room-standard', 2), 'family': (6, 190, 'room-family', 4)},
}
