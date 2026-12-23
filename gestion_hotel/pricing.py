"""Calcul du prix d'une réservation client.

Formule :  pour chaque chambre réservée, (prix de la nuit du type choisi + supplément de la formule)
           × nombre de nuits ; puis les services choisis (par séjour, par nuit ou par personne payante).
Une chambre est facturée à la nuit, quel que soit le nombre de personnes qu'elle accueille
(la capacité est vérifiée par le formulaire). Les enfants de moins de 11 ans ne paient pas les
services facturés « par personne ».
Cette logique est dupliquée côté navigateur (affichage en direct) ; le serveur recalcule toujours.
"""
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from .models import HotelService

FREE_UNDER_AGE = 11
TWO_PLACES = Decimal('0.01')


def money(v):
    return Decimal(v).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def chargeable_persons(persons, ages):
    return persons - sum(1 for a in ages if a < FREE_UNDER_AGE)


@dataclass
class Quote:
    nights: int
    chargeable: int
    room_lines: list = field(default_factory=list)   # [(catégorie, prix/nuit, montant)]
    extras: list = field(default_factory=list)       # [{'name','price','billing','amount'}]

    @property
    def rooms_total(self):
        return sum((amount for _, _, amount in self.room_lines), Decimal(0))

    @property
    def extras_total(self):
        return sum((Decimal(e['amount']) for e in self.extras), Decimal(0))

    @property
    def total(self):
        return money(self.rooms_total + self.extras_total)


def quote(hotel, room_types, nights, persons, ages, services, plan=None):
    """room_types : liste de catégories (une par chambre) ; services : objets HotelService ;
    plan : formule choisie (BookingPlan) dont le supplément s'ajoute au prix de chaque chambre par nuit."""
    prices = {key: price for key, _label, _count, price, _cap in hotel.room_types()}
    supplement = plan.supplement if plan is not None else Decimal(0)
    chargeable = chargeable_persons(persons, ages)
    q = Quote(nights=nights, chargeable=chargeable)
    for cat in room_types:
        unit = prices[cat] + supplement
        q.room_lines.append((cat, unit, money(unit * nights)))
    for s in services:
        mult = {HotelService.PER_STAY: 1, HotelService.PER_NIGHT: nights,
                HotelService.PER_PERSON: chargeable}[s.billing]
        q.extras.append({'name': s.name, 'price': str(s.price), 'billing': s.get_billing_display(),
                         'amount': str(money(s.price * mult))})
    return q
