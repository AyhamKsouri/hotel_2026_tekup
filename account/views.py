import secrets
import time

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.core.mail import send_mail
from django.http import JsonResponse
from django.urls import reverse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import crud
from .decorators import role_required
from .forms import (LoginForm, ProfileForm, ResetStep1Form, ResetStep2Form, ResetStep3Form,
                    SignupForm, UserAdminForm)
from .models import (ROLE_ADMIN, ROLE_CHEF, ROLE_CLEANER, ROLE_CLIENT,
                     ROLE_RECEPTIONIST, STAFF_ROLES)

User = get_user_model()
RESET_KEY = 'pwd_reset'


# ---------------------------------------------------------------- page d'accueil + espaces
def _bootstrapify(form):
    """Ajoute les classes Bootstrap (et is-invalid sur les champs en erreur)."""
    for name, f in form.fields.items():
        w = f.widget
        base = 'form-select' if isinstance(w, forms.Select) else 'form-control'
        cls = w.attrs.get('class', '').replace(' is-invalid', '')
        if form.is_bound and name in form.errors:
            base += ' is-invalid'
        w.attrs['class'] = f'{cls} {base}'.strip()
        w.attrs.setdefault('placeholder', f.label or name)
    return form


def home(request):
    """Vitrine publique du groupe : ses hôtels et les prochains événements."""
    from django.db.models import Count, Q as Q_
    from gestion_hotel.models import Event, Hotel
    from django.utils import timezone

    hotels = list(Hotel.objects.public()
                  .prefetch_related('gallery', 'amenities', 'plans', 'type_details')
                  .annotate(n_events=Count('events', filter=Q_(events__start__gte=timezone.now()), distinct=True)))
    for h in hotels:
        h.cover = h.cover_url()
        h.price_from = h.min_price()
    hotels.sort(key=lambda h: (not h.cover, -h.n_events, -h.stars, h.name))
    # l'hôtel mis en avant : le premier qui a une photo (sinon le premier tout court)
    featured = next((h for h in hotels if h.cover), hotels[0] if hotels else None)
    events = (Event.objects.filter(start__gte=timezone.now(), hotel__in=Hotel.objects.public())
              .select_related('hotel').order_by('start')[:3])
    return render(request, 'home.html', {
        'hotels': hotels[:6], 'n_hotels': len(hotels), 'events': events, 'featured': featured,
        'n_rooms': sum(h.total_rooms for h in hotels),
        'cities': sorted({h.city for h in hotels}),
    })


# ---------------------------------------------------------------- connexion unique (tous les rôles)
LOGIN_MAX_FAILS = 5
LOGIN_LOCK_SECONDS = 15 * 60


def _fail_key(request, identifier):
    ip = request.META.get('REMOTE_ADDR', '')
    return f'login-fails:{identifier.strip().lower()}:{ip}'


def _safe_next(request):
    nxt = request.POST.get('next') or request.GET.get('next') or ''
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return nxt
    return ''


def _auth_photo():
    """Une vraie photo d'hôtel du groupe pour illustrer les pages de connexion."""
    from gestion_hotel.models import Hotel, HotelImage
    img = HotelImage.objects.filter(hotel__in=Hotel.objects.public()).order_by('pk').first()
    return img.image.url if img else ''


def login_view(request):
    """Une seule page de connexion : chacun arrive ensuite dans SON espace selon son rôle."""
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = LoginForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        ident = form.cleaned_data['identifier']
        key = _fail_key(request, ident)
        if cache.get(key, 0) >= LOGIN_MAX_FAILS:
            form.add_error(None, 'Trop de tentatives. Réessayez dans 15 minutes ou réinitialisez '
                                 'votre mot de passe.')
        else:
            user = authenticate(request, username=ident, password=form.cleaned_data['password'])
            if user is None:
                cache.set(key, cache.get(key, 0) + 1, LOGIN_LOCK_SECONDS)
                form.add_error(None, 'E-mail / CIN ou mot de passe incorrect.')
            else:
                cache.delete(key)
                login(request, user)
                return redirect(_safe_next(request) or 'dashboard')
    return render(request, 'account/login.html', {'form': _bootstrapify(form), 'next': _safe_next(request),
                                                  'auth_photo': _auth_photo()})


def signup_view(request):
    """Inscription publique : compte CLIENT uniquement, connecté directement."""
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = SignupForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user, backend='account.backends.EmailOrCinBackend')
        messages.success(request, f'Compte créé. Bienvenue {user.prenom}.')
        return redirect(_safe_next(request) or 'client_hotels')
    return render(request, 'account/signup.html', {'form': _bootstrapify(form), 'next': _safe_next(request),
                                                   'auth_photo': _auth_photo()})


def _signup(request, form_class, template, welcome, after):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = form_class(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user, backend='account.backends.EmailOrCinBackend')
        messages.success(request, welcome.format(p=user.prenom))
        return redirect(after)
    return render(request, template, {'form': _bootstrapify(form), 'auth_photo': _auth_photo()})


def signup_pro(request):
    """Professionnel de l'hôtellerie : compte sans hôtel, qui ne voit que les offres d'emploi
    jusqu'à son embauche."""
    from .forms import StaffSignupForm
    return _signup(request, StaffSignupForm, 'account/signup_pro.html',
                   'Compte créé. Complétez votre profil pour être vu des recruteurs, {p}.', 'my_profile')


def signup_owner(request):
    """Propriétaire : il crée son hôtel, qui reste invisible jusqu'à sa validation."""
    from .forms import OwnerSignupForm
    return _signup(request, OwnerSignupForm, 'account/signup_owner.html',
                   'Compte créé. Présentez maintenant votre hôtel, {p} : il sera vérifié avant d\'être en ligne.',
                   'hotel_new')


def espace(request, slug):
    """Anciennes adresses « /espace/<rôle>/ » : il n'y a plus qu'une page de connexion."""
    return redirect('login')


@require_POST
def logout_view(request):
    logout(request)
    return redirect('home')


# ---------------------------------------------------------------- mot de passe oublié (3 étapes)
def _mask_email(email):
    name, _, domain = email.partition('@')
    return f"{name[:2]}{'*' * max(len(name) - 2, 1)}@{domain}"


def _reset_state(request):
    return request.session.get(RESET_KEY)


def reset_step1(request):
    """Étape 1 : CIN + e-mail du même compte -> génération et envoi du code à 6 chiffres."""
    form = ResetStep1Form(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = User.objects.filter(cin=form.cleaned_data['cin'].strip(),
                                   email__iexact=form.cleaned_data['email'].strip(),
                                   is_active=True).first()
        if user is None:
            form.add_error(None, "Aucun compte ne correspond à ce CIN et à cet e-mail.")
        else:
            code = f'{secrets.randbelow(10 ** 6):06d}'
            request.session[RESET_KEY] = {
                'uid': user.pk, 'hash': make_password(code),
                'expires': time.time() + settings.PASSWORD_RESET_CODE_TTL,
                'attempts': 0, 'verified': False,
            }
            send_mail('Code de réinitialisation du mot de passe',
                      f'Votre code de vérification est : {code}\n'
                      f'Il est valable {settings.PASSWORD_RESET_CODE_TTL // 60} minutes.',
                      None, [user.email])
            messages.info(request, 'Un code à 6 chiffres a été envoyé à votre e-mail.')
            if settings.DEBUG and 'console' in settings.EMAIL_BACKEND:
                # Aide au développement uniquement : le code est aussi dans la console du serveur.
                messages.warning(request, f'[Mode développement] Votre code : {code}')
            return redirect('reset_step2')
    return render(request, 'account/reset_step1.html', {'auth_photo': _auth_photo(), 'form': _bootstrapify(form)})


def reset_step2(request):
    """Étape 2 : saisie du même code."""
    state = _reset_state(request)
    if not state:
        return redirect('reset_step1')
    form = ResetStep2Form(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if time.time() > state['expires']:
            request.session.pop(RESET_KEY, None)
            messages.error(request, 'Le code a expiré. Recommencez.')
            return redirect('reset_step1')
        state['attempts'] += 1
        if state['attempts'] > settings.PASSWORD_RESET_MAX_ATTEMPTS:
            request.session.pop(RESET_KEY, None)
            messages.error(request, 'Trop de tentatives. Recommencez.')
            return redirect('reset_step1')
        if check_password(form.cleaned_data['code'], state['hash']):
            state['verified'] = True
            request.session[RESET_KEY] = state
            return redirect('reset_step3')
        request.session[RESET_KEY] = state
        form.add_error('code', 'Code incorrect.')
    user = User.objects.filter(pk=state['uid']).only('email').first()
    return render(request, 'account/reset_step2.html', {'auth_photo': _auth_photo(), 
        'form': _bootstrapify(form), 'masked_email': _mask_email(user.email) if user else ''})


def reset_step3(request):
    """Étape 3 : nouveau mot de passe (uniquement si le code a été validé)."""
    state = _reset_state(request)
    if not state:
        return redirect('reset_step1')
    if not state.get('verified'):
        return redirect('reset_step2')
    user = User.objects.filter(pk=state['uid'], is_active=True).first()
    if user is None:
        request.session.pop(RESET_KEY, None)
        return redirect('reset_step1')
    form = ResetStep3Form(request.POST or None)
    form.instance = user
    if request.method == 'POST' and form.is_valid():
        user.set_password(form.cleaned_data['password1'])
        user.save(update_fields=['password'])
        request.session.pop(RESET_KEY, None)
        # Connexion automatique puis redirection vers le tableau de bord du rôle
        # (admin / client / réceptionniste / agent de nettoyage / chef).
        login(request, user, backend='account.backends.EmailOrCinBackend')
        messages.success(request, f'Mot de passe modifié. Bienvenue {user.prenom} !')
        return redirect('dashboard')
    return render(request, 'account/reset_step3.html', {'auth_photo': _auth_photo(), 'form': _bootstrapify(form)})


# ---------------------------------------------------------------- tableaux de bord
DASHBOARD_ROLES = {
    ROLE_CLIENT: 'client', ROLE_ADMIN: 'admin', ROLE_RECEPTIONIST: 'receptionist',
    ROLE_CLEANER: 'cleaner', ROLE_CHEF: 'chef', 'rh': 'rh',
}


@login_required
def dashboard(request):
    """Un tableau de bord par rôle, centré sur ce que la personne fait aujourd'hui."""
    from decimal import Decimal
    from gestion_hotel.models import Hotel
    from gestion_repas.models import Menu, StockProduct
    from gestion_rooms import services
    from gestion_rooms.models import CleaningTask, Invoice, Reservation, Room
    from django.db.models import F, Sum
    from django.utils import timezone
    from account.templatetags.ui import tnd

    user, today = request.user, timezone.localdate()
    role = user.role
    stats, ctx = [], {}
    if user.is_hotel_staff and not user.hotel_id:      # sans emploi : seulement la recherche d'emploi
        from gestion_rh.recruit_views import seeker_dashboard
        return seeker_dashboard(request)
    if role == ROLE_ADMIN:
        from gestion_hotel.forecast import forecast
        month_start = today.replace(day=1)
        rows = []
        for h in user.managed_hotels().filter(completed_step__gte=3).order_by('name'):
            res = Reservation.objects.filter(room__hotel=h)
            revenue = (Invoice.objects.filter(reservation__room__hotel=h, status=Invoice.PAID,
                                              paid_at__date__gte=month_start)
                       .aggregate(t=Sum('amount'))['t'] or Decimal(0))
            rooms = h.rooms.count()
            in_house = res.filter(status=Reservation.CHECKED_IN).count()
            rows.append({'hotel': h, 'rooms': rooms, 'in_house': in_house,
                         'occupancy': round(100 * in_house / rooms) if rooms else 0,
                         'arrivals': res.filter(status=Reservation.CONFIRMED, check_in=today).count(),
                         'late': res.filter(status=Reservation.CONFIRMED, check_in__lt=today).count(),
                         'pending': len(services.pending_claims(h.pk)),
                         'revenue': revenue, 'staff': h.staff.filter(is_active=True).count(),
                         'rh': h.staff.filter(role='rh', is_active=True).first(),
                         'forecast7': (forecast(h, days=7) or {}).get('week_rate')})
        total_rooms = sum(r['rooms'] for r in rows)
        total_in = sum(r['in_house'] for r in rows)
        stats = [('Hôtels', len(rows)),
                 ('Taux d\'occupation', f"{round(100 * total_in / total_rooms) if total_rooms else 0} %"),
                 ('Demandes à traiter', sum(r['pending'] for r in rows)),
                 ('Encaissé ce mois', tnd(sum((r['revenue'] for r in rows), Decimal(0)), 0))]
        ctx = {'hotel_rows': rows, 'drafts': user.managed_hotels().filter(completed_step__lt=3),
               'unverified': user.managed_hotels().filter(completed_step__gte=3).exclude(status='approved'),
               'to_review': Hotel.objects.filter(status='pending').count() if user.is_superuser else 0}
    elif role == ROLE_RECEPTIONIST:
        mine = Reservation.objects.filter(room__hotel_id=user.hotel_id).select_related('client', 'room')
        stats = [
            ('Demandes à traiter', len(services.pending_claims(user.hotel_id)) if user.hotel_id else 0),
            ('Arrivées attendues', mine.filter(status=Reservation.CONFIRMED, check_in=today).count()),
            ('Arrivées en retard', mine.filter(status=Reservation.CONFIRMED, check_in__lt=today).count()),
            ('Départs du jour', mine.filter(status=Reservation.CHECKED_IN, check_out__lte=today).count()),
            ('Séjours en cours', mine.filter(status=Reservation.CHECKED_IN).count()),
            ('Factures impayées', Invoice.objects.filter(
                reservation__room__hotel_id=user.hotel_id, status=Invoice.UNPAID).count()),
            ('Chambres disponibles', Room.objects.filter(
                hotel_id=user.hotel_id, status=Room.AVAILABLE).count()),
        ]
        ctx = {'arrivals': mine.filter(status=Reservation.CONFIRMED, check_in=today).order_by('room__number')[:8],
               'departures': mine.filter(status=Reservation.CHECKED_IN, check_out__lte=today)
               .order_by('room__number')[:8]}
    elif role == 'rh':
        from gestion_rh.views import hr_summary
        hr = hr_summary(user)
        stats = [('Employés actifs', hr['active']), ('Absents aujourd\'hui', len(hr['away'])),
                 ('Congés à valider', len(hr['pending'])),
                 ('Paie du mois (net)', tnd(hr['payroll_total'], 0))]
        ctx = {'hr': hr}
    elif role == ROLE_CLEANER:
        services.notify_due_cleaning()
        mine = CleaningTask.objects.for_cleaner(user).select_related('room')
        stats = [
            ('À nettoyer', mine.filter(status=CleaningTask.PENDING).count()),
            ('En retard', mine.filter(status=CleaningTask.PENDING, scheduled_for__lte=timezone.now()).count()),
            ('Déjà nettoyées', mine.filter(status=CleaningTask.DONE).count()),
        ]
        ctx = {'tasks': mine.filter(status=CleaningTask.PENDING).order_by('scheduled_for')[:12],
               'now': timezone.now()}
    elif role == ROLE_CHEF:
        menus = Menu.objects.filter(hotel_id=user.hotel_id)
        stock = StockProduct.objects.filter(hotel_id=user.hotel_id)
        today_menus = menus.filter(date=today)
        low_stock = stock.filter(quantity__lte=F('threshold'))
        stats = [
            ('Plats aujourd\'hui', today_menus.count()),
            ('Tous les plats', menus.count()),
            ('Produits en stock', stock.count()),
            ('Alertes stock bas', low_stock.count()),
        ]
        ctx = {
            'chef_today_menus': today_menus[:8],
            'chef_low_stock': low_stock[:6],
            'chef_recent_stock': stock.order_by('-updated_at')[:6],
            'chef_stock_by_cat': [{'key': key, 'label': label, 'total': stock.filter(category=key).count(),
                                   'low': low_stock.filter(category=key).count()}
                                  for key, label in StockProduct.CATEGORY_CHOICES],
        }
    else:
        mine = Reservation.objects.filter(client=user)
        upcoming = (mine.filter(check_out__gte=today)
                    .exclude(status__in=[Reservation.CANCELLED, Reservation.REFUSED, Reservation.CHECKED_OUT])
                    .select_related('room__hotel').order_by('check_in'))
        unpaid = Invoice.objects.filter(reservation__client=user, status=Invoice.UNPAID)
        stats = [
            ('Mes réservations', mine.count()),
            ('Séjours à venir', upcoming.count()),
            ('Factures impayées', unpaid.count()),
        ]
        nxt = upcoming.first()
        ctx = {'upcoming': upcoming[:6], 'unpaid_total': unpaid.aggregate(t=Sum('amount'))['t'] or 0,
               'next_stay': nxt, 'next_cover': nxt.room.hotel.cover_url() if nxt and nxt.room.hotel_id else '',
               'next_days': (nxt.check_in - today).days if nxt else None,
               'past': mine.filter(status=Reservation.CHECKED_OUT).count(),
               'hotels': Hotel.objects.public().count()}
    notes = list(user.notifications.filter(is_read=False)[:6])
    return render(request, f'dashboards/{DASHBOARD_ROLES.get(role, "client")}.html',
                  {'stats': stats, 'notes': notes, 'today': today, **ctx})


# ---------------------------------------------------------------- mon compte (tous les rôles)
@login_required
def profile(request):
    """Chacun corrige son nom et son téléphone et change son mot de passe.
    L'e-mail et le CIN servent à se connecter et à réinitialiser le mot de passe : non modifiables ici."""
    user = request.user
    info = ProfileForm(request.POST if request.POST.get('action') == 'info' else None, instance=user)
    pwd = PasswordChangeForm(user, request.POST if request.POST.get('action') == 'password' else None)
    if request.method == 'POST':
        if request.POST.get('action') == 'info' and info.is_valid():
            info.save()
            messages.success(request, 'Profil mis à jour.')
            return redirect('profile')
        if request.POST.get('action') == 'password' and pwd.is_valid():
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, pwd.save())
            messages.success(request, 'Mot de passe modifié.')
            return redirect('profile')
    return render(request, 'account/profile.html', {
        'info': _bootstrapify(info), 'pwd': crud.bootstrapify(pwd)})


# ---------------------------------------------------------------- notifications
@login_required
def notifications(request):
    if request.user.role == ROLE_CLEANER:
        from gestion_rooms import services
        services.notify_due_cleaning()
    items = request.user.notifications.all()[:50]
    return render(request, 'account/notifications.html', {'items': items})


@login_required
@require_POST
def notifications_read(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return redirect('notifications')


@login_required
def notifications_poll(request):
    """Appelé périodiquement par le navigateur : déclenche les rappels de nettoyage dus."""
    if request.user.role == ROLE_CLEANER:
        from gestion_rooms import services
        services.notify_due_cleaning()
    unread = request.user.notifications.filter(is_read=False)
    return JsonResponse({'count': unread.count(),
                         'latest': [n.message for n in unread[:3]]})


# ---------------------------------------------------------------- admin : gestion des utilisateurs
def _user_scope(admin):
    """Super-administrateur : tout le monde. Administrateur : lui-même et le personnel de SES hôtels."""
    if admin.is_superuser:
        return User.objects.all()
    return User.objects.filter(Q(pk=admin.pk) | Q(role__in=STAFF_ROLES, hotel__in=admin.managed_hotels()))


@role_required(ROLE_ADMIN)
def user_list(request):
    qs = _user_scope(request.user).select_related('hotel')
    role = request.GET.get('role')
    if role:
        qs = qs.filter(role=role)
    return crud.list_page(
        request, title='Équipe' if not request.user.is_superuser else 'Utilisateurs',
        subtitle='Le personnel de vos hôtels' if not request.user.is_superuser else 'Tous les comptes du groupe',
        queryset=qs, base_name='user', add_label='Ajouter un membre',
        columns=[('CIN', lambda u: u.cin), ('Nom', lambda u: u.full_name),
                 ('E-mail', lambda u: u.email), ('Téléphone', lambda u: u.telephone),
                 ('Rôle', lambda u: u.role_label),
                 ('Hôtel', lambda u: u.hotel.name if u.hotel_id else '—'),
                 ('Actif', lambda u: 'Oui' if u.is_active else 'Non')],
        filters={'name': 'role', 'value': role,
                 'choices': [c for c in User._meta.get_field('role').choices
                             if request.user.is_superuser or c[0] in STAFF_ROLES]})


@role_required(ROLE_ADMIN)
def user_add(request):
    return crud.form_page(request, form_class=UserAdminForm, title='Nouvel utilisateur',
                          form_kwargs={'admin': request.user}, success_url='user_list')


def _protected_admin(request, target):
    """Un administrateur ordinaire ne peut ni modifier ni supprimer un AUTRE administrateur."""
    return target.role == ROLE_ADMIN and target.pk != request.user.pk and not request.user.is_superuser


@role_required(ROLE_ADMIN)
def user_edit(request, pk):
    from django.shortcuts import get_object_or_404
    target = get_object_or_404(_user_scope(request.user), pk=pk)
    if _protected_admin(request, target):
        raise PermissionDenied
    return crud.form_page(request, form_class=UserAdminForm, title='Modifier l\'utilisateur',
                          instance=target,
                          form_kwargs={'admin': request.user}, success_url='user_list')


@role_required(ROLE_ADMIN)
def user_delete(request, pk):
    from django.shortcuts import get_object_or_404
    if pk == request.user.pk:
        messages.error(request, 'Vous ne pouvez pas supprimer votre propre compte.')
        return redirect('user_list')
    target = get_object_or_404(_user_scope(request.user), pk=pk)
    if _protected_admin(request, target):
        raise PermissionDenied
    if _has_history(target):
        # supprimer effacerait ses réservations, factures ou fiches de paie : on désactive le compte
        if request.method == 'POST':
            target.is_active = False
            target.save(update_fields=['is_active'])
            messages.success(request, f'{target.full_name} ne peut plus se connecter. Son historique '
                                      '(réservations, factures, paie) est conservé.')
            return redirect('user_list')
        return render(request, 'crud/confirm_delete.html', {
            'object_label': f'{target.full_name} ({target.email})', 'back_url': reverse('user_list'),
            'deactivate': True})
    return crud.delete_page(request, model=User, pk=pk, success_url='user_list',
                            queryset=_user_scope(request.user),
                            label=lambda u: f'{u.full_name} ({u.email})')


def _has_history(user):
    from gestion_rh.models import Payslip
    return (user.reservations.exists() or user.bookings.exists() or user.hotels.exists()
            or Payslip.objects.filter(user=user).exists())
