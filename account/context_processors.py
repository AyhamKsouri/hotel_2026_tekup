"""Navigation par rôle et choix de la mise en page (site client ou back-office du personnel)."""
from .models import ROLE_ADMIN, ROLE_CHEF, ROLE_CLEANER, ROLE_CLIENT, ROLE_HR, ROLE_RECEPTIONIST

# (section, [(libellé, nom d'URL, icône Bootstrap Icons)])
ME = ('Moi', [('Mon espace (congés, paie)', 'rh_my_space', 'bi-person-badge'),
              ('Mon profil et CV', 'my_profile', 'bi-person-vcard')])
# professionnel inscrit mais sans hôtel : uniquement sa recherche d'emploi
SEEKER = [('Recherche d\'emploi', [('Tableau de bord', 'dashboard', 'bi-grid'),
                                   ('Offres d\'emploi', 'job_board', 'bi-briefcase'),
                                   ('Mes candidatures', 'my_applications', 'bi-send'),
                                   ('Propositions reçues', 'my_proposals', 'bi-envelope-paper'),
                                   ('Mon profil et CV', 'my_profile', 'bi-person-vcard')])]
RECRUIT = ('Recrutement', [('Offres d\'emploi', 'recruit_offers', 'bi-briefcase'),
                           ('Candidats', 'recruit_talent', 'bi-person-lines-fill'),
                           ('Propositions envoyées', 'recruit_proposals', 'bi-envelope-paper')])
NAV = {
    ROLE_CLIENT: [
        ('', [('Accueil', 'dashboard', 'bi-house'),
              ('Hôtels', 'client_hotels', 'bi-building'),
              ('Mes séjours', 'client_reservations', 'bi-calendar-check'),
              ('Factures', 'client_invoices', 'bi-receipt'),
              ('Restaurant', 'client_menu', 'bi-cup-hot'),
              ('Événements', 'client_events', 'bi-stars')]),
    ],
    ROLE_ADMIN: [
        ('Pilotage', [('Vue d\'ensemble', 'dashboard', 'bi-grid'),
                      ('Mes hôtels', 'hotel_list', 'bi-building')]),
        ('Exploitation', [('Réservations', 'reservation_list', 'bi-journal-text'),
                          ('Chambres', 'room_availability', 'bi-door-closed'),
                          ('Factures', 'invoice_list', 'bi-receipt'),
                          ('Événements', 'event_list', 'bi-stars')]),
        ('Personnel', [('Équipe', 'rh_team', 'bi-people'),
                       ('Paie', 'rh_payroll', 'bi-wallet2'),
                       ('Congés', 'rh_leaves', 'bi-calendar2-week')]),
        ('Recruter un RH', [('Offres de RH', 'recruit_offers', 'bi-briefcase'),
                            ('Candidats RH', 'recruit_talent', 'bi-person-lines-fill'),
                            ('Propositions envoyées', 'recruit_proposals', 'bi-envelope-paper')]),
        ('Analyse IA', [('Prévisions et conseils', 'ai_owner', 'bi-graph-up-arrow'),
                        ('Personnel et recrutement', 'ai_hr', 'bi-people')]),
    ],
    ROLE_HR: [
        ('Personnel', [('Vue d\'ensemble', 'dashboard', 'bi-grid'),
                       ('Équipe', 'rh_team', 'bi-people'),
                       ('Congés', 'rh_leaves', 'bi-calendar2-week'),
                       ('Paie', 'rh_payroll', 'bi-wallet2')]),
        RECRUIT,
        ('Analyse IA', [('Équipe et recrutement', 'ai_hr', 'bi-graph-up-arrow'),
                        ('Modèles et méthodes', 'ai_models', 'bi-cpu')]),
        ME,
    ],
    ROLE_RECEPTIONIST: [
        ('Journée', [('Vue d\'ensemble', 'dashboard', 'bi-grid'),
                     ('Arrivées et départs', 'reception_today', 'bi-sun'),
                     ('Demandes à traiter', 'claimed_list', 'bi-inbox')]),
        ('Réservations', [('Toutes les réservations', 'reservation_list', 'bi-journal-text'),
                          ('Réserver au comptoir', 'reservation_add', 'bi-plus-square'),
                          ('Calendrier des chambres', 'reception_calendar', 'bi-calendar3')]),
        ('Chambres', [('Tableau des chambres', 'room_availability', 'bi-door-closed'),
                      ('Planifier le ménage', 'cleaning_list', 'bi-brush')]),
        ('Clients', [('Fiches clients', 'reception_clients', 'bi-person-vcard'),
                     ('Factures', 'invoice_list', 'bi-receipt')]),
        ME,
    ],
    ROLE_CLEANER: [
        ('Ménage', [('Vue d\'ensemble', 'dashboard', 'bi-grid'),
                    ('Chambres à nettoyer', 'cleaner_todo', 'bi-brush'),
                    ('Déjà nettoyées', 'cleaner_done', 'bi-check2-square')]),
        ME,
    ],
    ROLE_CHEF: [
        ('Cuisine', [('Vue d\'ensemble', 'dashboard', 'bi-grid'),
                     ('Menu de la semaine', 'menu_week', 'bi-calendar2-week'),
                     ('Menu du jour', 'menu_today', 'bi-cup-hot'),
                     ('Historique des plats', 'menu_list', 'bi-journal')]),
        ('Réserve', [('Stock', 'stock_list', 'bi-box-seam'),
                     ('Liste de courses', 'shopping_list', 'bi-cart3')]),
        ME,
    ],
}
SUPERUSER_EXTRA = ('Groupe', [('Hôtels à vérifier', 'review_queue', 'bi-patch-check'),
                              ('Tous les comptes', 'user_list', 'bi-person-gear')])
# le super-administrateur a sa propre section : l'analyse du groupe entier, puis le détail par hôtel
SUPERUSER_AI = ('Analyse IA', [('Vue du groupe', 'ai_group', 'bi-cpu'),
                               ('Prévisions par hôtel', 'ai_owner', 'bi-graph-up-arrow'),
                               ('Personnel par hôtel', 'ai_hr', 'bi-people'),
                               ('Modèles et méthodes', 'ai_models', 'bi-diagram-3')])


def navigation(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {'app_shell': 'shells/client.html'}
    if user.is_hotel_staff and not user.hotel_id:
        sections = SEEKER
    else:
        sections = list(NAV.get(user.role, []))
    if user.is_superuser:
        sections = [s for s in sections if s[0] != 'Analyse IA'] + [SUPERUSER_AI, SUPERUSER_EXTRA]
    counts = {}
    if user.is_superuser:
        from gestion_hotel.models import Hotel
        counts['review_queue'] = Hotel.objects.filter(status='pending').count()
    if user.is_hotel_staff and not user.hotel_id:
        from gestion_rh.models import JobProposal
        counts['my_proposals'] = JobProposal.objects.filter(candidate=user, status='pending').count()
    return {
        'nav_sections': sections, 'nav_counts': counts,
        'nav_items': [(label, name) for _, items in sections for label, name, _icon in items],
        'unread_notifications': user.notifications.filter(is_read=False).count(),
        # les clients gardent la mise en page du site ; le personnel a son back-office
        'app_shell': 'shells/client.html' if user.role == ROLE_CLIENT else 'shells/staff.html',
    }


def site(request):
    from django.conf import settings
    # change à chaque refonte : force les navigateurs à recharger site.css, site.js et le logo
    return {'HOTEL_NAME': settings.HOTEL_NAME, 'ASSET_VERSION': '2026-12-23i'}
