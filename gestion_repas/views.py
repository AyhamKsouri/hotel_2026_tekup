from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from account import crud
from account.decorators import hotel_staff_required
from account.models import ROLE_CHEF

from gestion_rooms.views import safe_next

from .forms import MenuForm, StockForm
from .models import Menu, StockProduct


def _menus(request):
    return Menu.objects.filter(hotel_id=request.user.hotel_id)


def _stock(request):
    return StockProduct.objects.filter(hotel_id=request.user.hotel_id)


def _chef_form(request, *, form_class, title, success_url, instance=None, form_kwargs=None, subtitle=''):
    """Formulaire chef avec prise en charge de l'import local d'image (multipart).
    Un nouvel élément est rattaché à l'hôtel du chef."""
    if instance is None:
        instance = form_class._meta.model(hotel_id=request.user.hotel_id)
    form = form_class(request.POST or None, request.FILES or None, instance=instance, **(form_kwargs or {}))
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Enregistré avec succès.')
        return redirect(safe_next(request, reverse(success_url)))
    return render(request, 'repas/chef_form.html', {
        'dish_names': (_menus(request).values_list('name', flat=True).distinct().order_by('name')[:300]
                       if form_class is MenuForm else []),
        'form': crud.bootstrapify(form),
        'title': title,
        'subtitle': subtitle,
        'back_url': reverse(success_url),
        'instance': instance if instance.pk else None,
    })


def _render_menu_list(request, *, queryset, title, subtitle, is_today, add_url_name, edit_url_name, delete_url_name):
    cat = request.GET.get('category', '')
    q = (request.GET.get('q') or '').strip()
    date_filter = request.GET.get('date', '') if not is_today else ''
    try:                                   # date invalide dans l'URL : filtre ignoré (pas d'erreur 500)
        date.fromisoformat(date_filter) if date_filter else None
    except ValueError:
        date_filter = ''
    qs = queryset
    if cat:
        qs = qs.filter(category=cat)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(description__icontains=q))
    if date_filter:
        qs = qs.filter(date=date_filter)
    rows = [{
        'obj': item,
        'edit_url': reverse(edit_url_name, args=[item.pk]),
        'delete_url': reverse(delete_url_name, args=[item.pk]),
    } for item in qs]
    return render(request, 'repas/menu_list.html', {
        'title': title,
        'subtitle': subtitle,
        'is_today': is_today,
        'rows': rows,
        'add_url': reverse(add_url_name),
        'categories': Menu.CATEGORY_CHOICES,
        'selected_category': cat,
        'selected_date': date_filter,
        'search': q,
    })


# ------------------------------------------------------------------ Menu d'aujourd'hui (CRUD)
@hotel_staff_required(ROLE_CHEF)
def menu_today(request):
    today = timezone.localdate()
    return _render_menu_list(
        request,
        queryset=_menus(request).filter(date=today),
        title="Menu d'aujourd'hui",
        subtitle=today.strftime('%d/%m/%Y'),
        is_today=True,
        add_url_name='menu_today_add',
        edit_url_name='menu_today_edit',
        delete_url_name='menu_today_delete',
    )


@hotel_staff_required(ROLE_CHEF)
def menu_today_add(request):
    return _chef_form(
        request,
        form_class=MenuForm,
        form_kwargs={'today_only': True},
        title="Ajouter un plat au menu d'aujourd'hui",
        subtitle=timezone.localdate().strftime('%d/%m/%Y'),
        success_url='menu_today',
    )


@hotel_staff_required(ROLE_CHEF)
def menu_today_edit(request, pk):
    obj = get_object_or_404(_menus(request), pk=pk, date=timezone.localdate())
    return _chef_form(
        request,
        form_class=MenuForm,
        form_kwargs={'today_only': True},
        instance=obj,
        title="Modifier le plat d'aujourd'hui",
        subtitle=obj.date.strftime('%d/%m/%Y'),
        success_url='menu_today',
    )


@hotel_staff_required(ROLE_CHEF)
def menu_today_delete(request, pk):
    return crud.delete_page(
        request,
        model=Menu,
        pk=pk,
        success_url='menu_today',
        label=lambda m: m.name,
        queryset=_menus(request).filter(date=timezone.localdate()),
    )


# ------------------------------------------------------------------ Tous les menus (CRUD)
@hotel_staff_required(ROLE_CHEF)
def menu_list(request):
    return _render_menu_list(
        request,
        queryset=_menus(request),
        title='Tous les menus',
        subtitle='Historique et planification des plats',
        is_today=False,
        add_url_name='menu_add',
        edit_url_name='menu_edit',
        delete_url_name='menu_delete',
    )


@hotel_staff_required(ROLE_CHEF)
def menu_add(request):
    """Ajout d'un plat ; depuis le planning, la date et le type sont déjà choisis (?date=&category=)."""
    instance = Menu(hotel_id=request.user.hotel_id)
    try:
        instance.date = date.fromisoformat(request.GET.get('date', ''))
    except ValueError:
        pass
    if request.GET.get('category') in dict(Menu.CATEGORY_CHOICES):
        instance.category = request.GET['category']
    return _chef_form(
        request,
        form_class=MenuForm,
        instance=instance,
        title='Ajouter un plat au menu',
        subtitle=instance.date.strftime('%d/%m/%Y') if instance.date else '',
        success_url='menu_list',
    )


@hotel_staff_required(ROLE_CHEF)
def menu_edit(request, pk):
    obj = get_object_or_404(_menus(request), pk=pk)
    return _chef_form(
        request,
        form_class=MenuForm,
        instance=obj,
        title='Modifier le plat',
        success_url='menu_list',
    )


@hotel_staff_required(ROLE_CHEF)
def menu_delete(request, pk):
    return crud.delete_page(
        request,
        model=Menu,
        pk=pk,
        success_url='menu_list',
        label=lambda m: m.name,
        queryset=_menus(request),
    )


# ------------------------------------------------------------------ Stock des produits (CRUD)
@hotel_staff_required(ROLE_CHEF)
def stock_list(request):
    qs = _stock(request)
    cat = request.GET.get('category', '')
    q = (request.GET.get('q') or '').strip()
    low = request.GET.get('low', '')
    if cat:
        qs = qs.filter(category=cat)
    if q:
        qs = qs.filter(name__icontains=q)
    if low == '1':
        qs = qs.filter(quantity__lte=F('threshold'))
    low_count = _stock(request).filter(quantity__lte=F('threshold')).count()
    from django.db.models import Case, IntegerField, When
    qs = qs.annotate(low_first=Case(When(quantity__lte=F('threshold'), then=0), default=1,
                                    output_field=IntegerField())).order_by('low_first', 'category', 'name')
    return render(request, 'repas/stock_list.html', {
        'title': 'Stock des produits',
        'items': qs,
        'categories': StockProduct.CATEGORY_CHOICES,
        'selected_category': cat,
        'search': q,
        'low_only': low == '1',
        'low_count': low_count,
    })


@hotel_staff_required(ROLE_CHEF)
def stock_add(request):
    return _chef_form(
        request,
        form_class=StockForm,
        title='Nouveau produit en stock',
        success_url='stock_list',
    )


@hotel_staff_required(ROLE_CHEF)
def stock_edit(request, pk):
    obj = get_object_or_404(_stock(request), pk=pk)
    return _chef_form(
        request,
        form_class=StockForm,
        instance=obj,
        title='Modifier le produit',
        success_url='stock_list',
    )


@hotel_staff_required(ROLE_CHEF)
def stock_delete(request, pk):
    return crud.delete_page(
        request,
        model=StockProduct,
        pk=pk,
        success_url='stock_list',
        label=lambda p: p.name,
        queryset=_stock(request),
    )



# ------------------------------------------------------------------ planning de la semaine
def _week_start(raw, today):
    try:
        d = date.fromisoformat(raw) if raw else today
    except ValueError:
        d = today
    return d - timedelta(days=d.weekday())


@hotel_staff_required(ROLE_CHEF)
def menu_week(request):
    """Le menu de la semaine en une grille : les jours en colonnes, entrées / plats / desserts /
    boissons en lignes, un « + » dans chaque case. Pas besoin de remplir un formulaire par jour."""
    today = timezone.localdate()
    start = _week_start(request.GET.get('start'), today)
    days = [start + timedelta(days=i) for i in range(7)]
    dishes = list(_menus(request).filter(date__range=(days[0], days[-1])).order_by('name'))
    rows = []
    for key, label in Menu.CATEGORY_CHOICES:
        rows.append({'key': key, 'label': label, 'cells': [
            {'day': d, 'items': [m for m in dishes if m.date == d and m.category == key]} for d in days]})
    per_day = {d: sum(1 for m in dishes if m.date == d) for d in days}
    return render(request, 'repas/week.html', {
        'days': [(d, per_day[d]) for d in days], 'rows': rows, 'today': today, 'start': start,
        'prev': start - timedelta(days=7), 'next': start + timedelta(days=7), 'total': len(dishes),
        'here': request.get_full_path()})


@hotel_staff_required(ROLE_CHEF)
@require_POST
def menu_copy_day(request):
    """Recopie les plats d'un jour (la veille par défaut) sur un autre jour, sans doublon."""
    try:
        target = date.fromisoformat(request.POST.get('to', ''))
        source = date.fromisoformat(request.POST.get('from', '')) if request.POST.get('from') \
            else target - timedelta(days=1)
    except ValueError:
        messages.error(request, 'Date invalide.')
        return redirect('menu_week')
    have = set(_menus(request).filter(date=target).values_list('name', 'category'))
    copied = 0
    for m in _menus(request).filter(date=source):
        if (m.name, m.category) in have:
            continue
        Menu.objects.create(hotel_id=request.user.hotel_id, date=target, name=m.name, category=m.category,
                            description=m.description, price=m.price, image=m.image.name if m.image else '')
        copied += 1
    if copied:
        messages.success(request, f'{copied} plat{"s" if copied > 1 else ""} recopié{"s" if copied > 1 else ""} '
                                  f'du {source:%d/%m} vers le {target:%d/%m}.')
    else:
        messages.info(request, f'Rien à recopier : le {source:%d/%m} n\'a pas d\'autre plat.')
    return redirect(safe_next(request, f"{reverse('menu_week')}?start={_week_start(target.isoformat(), target)}"))


# ------------------------------------------------------------------ stock : ajustement rapide et courses
@hotel_staff_required(ROLE_CHEF)
@require_POST
def stock_adjust(request, pk):
    """Boutons − / + de la liste du stock : on retire ce qu'on a utilisé, on ajoute ce qui est livré."""
    product = get_object_or_404(_stock(request), pk=pk)
    try:
        delta = Decimal(request.POST.get('delta', '0').replace(',', '.'))
    except InvalidOperation:
        messages.error(request, 'Quantité invalide.')
        return redirect(safe_next(request, reverse('stock_list')))
    if abs(delta) > 10000 or product.quantity + delta > Decimal('999999'):
        messages.error(request, 'Quantité trop grande : modifiez la fiche du produit.')
        return redirect(safe_next(request, reverse('stock_list')))
    product.quantity = max(Decimal(0), product.quantity + delta)
    product.save(update_fields=['quantity', 'updated_at'])
    unit = product.get_unit_display()
    messages.success(request, f'{product.name} : {product.quantity.normalize():f} {unit} en stock.'
                     + (' Stock bas : pensez à en racheter.' if product.is_low else ''))
    return redirect(safe_next(request, reverse('stock_list')))


@hotel_staff_required(ROLE_CHEF)
def shopping_list(request):
    """Liste de courses imprimable : les produits sous le seuil, avec la quantité conseillée
    (de quoi revenir à deux fois le seuil d'alerte)."""
    low = _stock(request).filter(quantity__lte=F('threshold')).order_by('category', 'name')
    groups = []
    for key, label in StockProduct.CATEGORY_CHOICES:
        items = [{'p': p, 'buy': max(p.threshold * 2 - p.quantity, Decimal(1))} for p in low if p.category == key]
        if items:
            groups.append({'label': label, 'icon': StockProduct.CATEGORY_ICONS.get(key, 'bi-box-seam'),
                           'items': items})
    return render(request, 'repas/shopping.html', {'groups': groups, 'count': len(low),
                                                   'today': timezone.localdate()})
