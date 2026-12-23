"""Petits filtres d'affichage disponibles dans tous les gabarits (voir TEMPLATES['OPTIONS']['builtins'])."""
from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def get_item(mapping, key):
    """{{ dico|get_item:cle }}"""
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def tnd(value, decimals=2):
    """1234.5 -> « 1 234,50 TND » (format tunisien / français, espaces insécables)."""
    try:
        v = Decimal(value or 0)
    except (InvalidOperation, TypeError, ValueError):
        return value
    decimals = int(decimals)
    txt = f'{v:,.{decimals}f}'.replace(',', '\u202f').replace('.', ',')
    return f'{txt}\u00a0TND'


@register.filter
def initials(user):
    try:
        return f'{user.prenom[:1]}{user.nom[:1]}'.upper()
    except AttributeError:
        return ''


@register.filter
def stars(n):
    try:
        return '★' * int(n)
    except (TypeError, ValueError):
        return ''
