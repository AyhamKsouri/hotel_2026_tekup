"""Les pages « Analyse IA » en mots simples : une phrase pour la semaine, puis la liste de ce qu'il faut faire,
chaque point avec son bouton. Pas de pourcentage ni de jargon : ce texte est lu par un RH ou un propriétaire,
pas par un informaticien. Les calculs, eux, sont dans insights.py et matching.py."""
from django.urls import reverse
from django.utils.formats import date_format

from .insights import HIGH, LOW, cleaners_needed, plural

URGENT, DECIDE, PLAN, INFO = 'urgent', 'decide', 'plan', 'info'
KINDS = {URGENT: ('Urgent', 'bi-exclamation-octagon'), DECIDE: ('À décider', 'bi-hand-index'),
         PLAN: ('À prévoir', 'bi-calendar-event'), INFO: ('Bon à savoir', 'bi-lightbulb')}


def day(d, fmt='l j F'):
    return date_format(d, fmt)


def span(start, end):
    if start == end:
        return f'le {day(start)}'
    return f'du {day(start, "l j")} au {day(end)}' if start.month == end.month else f'du {day(start)} au {day(end)}'


def fullness(rate):
    return ('presque complet' if rate >= 90 else 'bien rempli' if rate >= 75
            else 'à moitié plein' if rate >= 50 else 'plutôt calme')


def item(kind, title, text, buttons=()):
    label, icon = KINDS[kind]
    return {'kind': kind, 'label': label, 'icon': icon, 'title': title, 'text': text, 'buttons': list(buttons)}


def link(label, url, primary=False):
    return {'label': label, 'url': url, 'primary': primary}


def post(label, url, primary=False):
    return {'label': label, 'url': url, 'primary': primary, 'post': True}


def week_sentence(fc):
    return (f'Cette semaine, l\'hôtel sera {fullness(fc["week_rate"])} : environ {fc["week_rooms"]} chambres '
            f'occupées sur {fc["capacity"]} chaque nuit.')


def staff_sentence(staff):
    if not staff:
        return ''
    peak = staff['peak']
    if peak and peak['gap']:
        return (f'Votre équipe de ménage est trop petite : {plural(peak["present"], "agent présent", "agents présents")} '
                f'pour {peak["need"]} nécessaires le jour le plus chargé.')
    return 'Votre équipe de ménage suffit pour les deux prochaines semaines.'


# ------------------------------------------------------------------ RH
def hr_todo(hotel, staff, leaves, ending, offers, here):
    todo = []
    if staff and staff['peak'] and staff['peak']['gap']:
        first = next(r for r in staff['days'] if r['gap'])
        gap = staff['peak']['gap']
        soon = (first['date'] - staff['days'][0]['date']).days < 7
        todo.append(item(URGENT if soon else PLAN, f'Trouver {plural(gap, "agent de ménage", "agents de ménage")} de plus',
                         f'À partir du {day(first["date"])}, l\'équipe ne suffira pas à entretenir les chambres '
                         f'({plural(staff["gap_days"], "jour", "jours")} sur les 14 prochains). Publiez une offre '
                         f'saisonnière, ou décalez des congés.',
                         [link('Publier une offre', reverse('recruit_offer_new'), True)]))
    for a in leaves:
        lv = a['leave']
        nxt = f'?next={here}'
        approve = post('Accepter', reverse('rh_leave_decide', args=[lv.pk, 'approve']) + nxt, a['level'] == 'ok')
        refuse = post('Refuser', reverse('rh_leave_decide', args=[lv.pk, 'refuse']) + nxt)
        todo.append(item(DECIDE, f'{lv.user.full_name} demande un congé {span(lv.start, lv.end)}',
                         f'{a["verdict"]}. {a["text"]}', [approve, refuse]))
    for o in offers:
        new = o['n_new']
        if new:
            todo.append(item(DECIDE, f'{plural(new, "nouvelle candidature", "nouvelles candidatures")} pour « {o["offer"].title} »',
                             'Les candidats sont déjà classés du meilleur au moins bon profil.',
                             [link('Les voir', reverse('recruit_offer', args=[o['offer'].pk]), True)]))
    for e in ending:
        c = e['contract']
        renew = e['rate'] is not None and e['rate'] >= 80
        todo.append(item(PLAN, f'Le contrat de {c.user.full_name} se termine le {day(c.end_date)}',
                         'Nous conseillons de le renouveler : l\'hôtel restera bien rempli après cette date.' if renew
                         else 'L\'hôtel sera plus calme après cette date : le renouvellement n\'est pas urgent.',
                         [link('Voir sa fiche', reverse('rh_employee', args=[c.user_id]))]))
    shown = 0
    for o in offers:
        best = next((p for p in o['people'] if p['app'] is None and p['m'].score >= 70), None)
        if best and shown < 2:
            u, m = best['user'], best['m']
            todo.append(item(INFO, f'{u.full_name} : {m.word.lower()} pour « {o["offer"].title} »',
                             f'{m.reason_text}. N\'a pas encore postulé : vous pouvez lui proposer le poste.',
                             [link('Proposer le poste', reverse('recruit_proposal_new', args=[u.pk]), True),
                              link('Voir le profil', reverse('recruit_candidate', args=[u.pk]))]))
            shown += 1
    return todo


# ------------------------------------------------------------------ propriétaire
def owner_todo(hotel, d, risky, rh, rh_candidates):
    todo = []
    high_risk = [x for x in risky if x['level'] == 'high']
    if risky:
        todo.append(item(URGENT if high_risk else PLAN,
                         f'Appeler {plural(len(risky), "client", "clients")} qui arrive{"nt" if len(risky) > 1 else ""} cette semaine',
                         'Ils ont déjà annulé ou ne sont pas venus par le passé. Un appel ou un acompte évite une chambre vide.',
                         [link('Voir qui appeler', '#clients', True)]))
    if d:
        cap = d['fc']['capacity']
        for p in d['periods']:
            rooms = round(p['rate'] * cap / 100)
            if p['kind'] == 'high':
                todo.append(item(DECIDE, f'{span(p["start"], p["end"]).capitalize()}, l\'hôtel sera presque complet',
                                 f'Environ {rooms} chambres sur {cap} seront occupées : vous pouvez augmenter vos prix '
                                 f'd\'environ 10 % ces nuits-là.',
                                 [link('Modifier les prix', reverse('hotel_rooms', args=[hotel.pk]), True)]))
            else:
                todo.append(item(DECIDE, f'{span(p["start"], p["end"]).capitalize()}, beaucoup de chambres resteront vides',
                                 f'Seulement {rooms} chambres sur {cap} environ seront occupées. Une promotion ou une offre '
                                 f'spéciale aiderait à les remplir.',
                                 [link('Modifier les prix', reverse('hotel_rooms', args=[hotel.pk]), True)]))
        peak = d['staffing']['peak']
        if peak and peak['gap']:
            who = f'Votre RH, {rh.full_name}, peut publier une offre saisonnière.' if rh else 'Il faut recruter.'
            todo.append(item(PLAN, f'Il manquera {plural(peak["gap"], "agent de ménage", "agents de ménage")}',
                             f'C\'est le {day(peak["date"])} que l\'écart sera le plus grand. {who}',
                             [link('Voir le personnel', reverse('ai_hr_hotel', args=[hotel.pk]))]))
    if not rh:
        if rh_candidates:
            u, m = rh_candidates[0]
            todo.append(item(URGENT, 'Cet hôtel n\'a pas de responsable RH',
                             f'{u.full_name} est un {m.word.lower()} : {m.reason_text[:1].lower() + m.reason_text[1:]}.',
                             [link('Proposer le poste', reverse('recruit_proposal_new', args=[u.pk]), True),
                              link('Voir tous les candidats', reverse('recruit_talent'))]))
        else:
            todo.append(item(URGENT, 'Cet hôtel n\'a pas de responsable RH',
                             'Publiez une offre : les RH inscrits sur la plateforme la verront.',
                             [link('Publier une offre', reverse('recruit_offer_new'), True)]))
    return todo


def hotel_word_rows(rows):
    """Comparaison des hôtels en mots."""
    return [{'hotel': r['hotel'], 'word': fullness(r['week']), 'rooms': r['fc']['week_rooms'], 'cap': r['fc']['capacity'],
             'revenue': r['revenue']['total'], 'rate': r['week']} for r in rows]
