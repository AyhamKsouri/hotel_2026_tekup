from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render


def role_required(*roles):
    """Réserve une vue aux utilisateurs connectés ayant l'un des rôles donnés."""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def hotel_staff_required(*roles):
    """Comme role_required, et le personnel (réception, cuisine, ménage) doit être rattaché à un hôtel :
    sans hôtel, il voit une page explicative (403) au lieu des données de tous les hôtels."""
    def decorator(view):
        @wraps(view)
        def inner(request, *args, **kwargs):
            if request.user.is_hotel_staff and not request.user.hotel_id:
                return render(request, 'account/no_hotel.html', status=403)
            return view(request, *args, **kwargs)
        return role_required(*roles)(inner)
    return decorator
