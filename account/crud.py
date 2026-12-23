"""Petites aides communes pour les écrans liste / formulaire / suppression."""
from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse


def bootstrapify(form):
    from django import forms
    for name, f in form.fields.items():
        w = f.widget
        if getattr(w, 'input_type', '') == 'checkbox':
            continue
        base = 'form-select' if isinstance(w, forms.Select) else 'form-control'
        if form.is_bound and name in form.errors:
            base += ' is-invalid'
        w.attrs['class'] = (w.attrs.get('class', '').replace('form-control', '').replace('form-select', '').replace('is-invalid', '').strip() + ' ' + base).strip()
    return form


PER_PAGE = 25


def paginate(request, queryset, per_page=PER_PAGE):
    """Page demandée (?page=) + la chaîne des autres paramètres pour construire les liens de page.
    Indispensable dès qu'un hôtel a des centaines de chambres : on n'affiche jamais tout d'un coup."""
    page = Paginator(queryset, per_page).get_page(request.GET.get('page'))
    keep = [(k, v) for k in request.GET for v in request.GET.getlist(k) if k != 'page' and v != '']
    return page, urlencode(keep)


def list_page(request, *, title, queryset, columns, base_name=None, add=True,
              extra_actions=(), filters=None, edit=True, delete=True, subtitle='',
              links=(), search=None, add_label='Ajouter', add_url_name=None, edit_if=None, delete_if=None,
              search_placeholder='Nom, CIN, e-mail, téléphone', per_page=PER_PAGE, empty_text='Aucun élément.'):
    """columns : [(en-tête, fonction(obj) -> texte)].
    extra_actions : [(libellé, nom_url, condition(obj))] -> boutons POST.
    links : [(libellé, nom_url, condition(obj))] -> liens GET (fiche, encaisser, imprimer…).
    filters : un filtre {'name','value','choices','label'} ou une liste de filtres.
    search : texte recherché (None = pas de champ de recherche).
    La liste est paginée (25 lignes par page par défaut)."""
    if isinstance(filters, dict):
        filters = [filters]
    page, page_query = paginate(request, queryset, per_page)
    rows = []
    for obj in page.object_list:
        actions = [(label, reverse(url, args=[obj.pk]))
                   for label, url, cond in extra_actions if cond is None or cond(obj)]
        rows.append({
            'cells': [fn(obj) for _, fn in columns],
            'actions': actions,
            'links': [(label, reverse(url, args=[obj.pk]))
                      for label, url, cond in links if cond is None or cond(obj)],
            'edit_url': (reverse(f'{base_name}_edit', args=[obj.pk])
                         if base_name and edit and (edit_if is None or edit_if(obj)) else None),
            'delete_url': (reverse(f'{base_name}_delete', args=[obj.pk])
                           if base_name and delete and (delete_if is None or delete_if(obj)) else None),
        })
    return render(request, 'crud/list.html', {
        'title': title, 'subtitle': subtitle, 'headers': [h for h, _ in columns], 'rows': rows,
        'add_url': (reverse(add_url_name) if add_url_name else
                    reverse(f'{base_name}_add') if base_name and add else None),
        'add_label': add_label, 'filters': filters or [], 'search': search,
        'search_placeholder': search_placeholder, 'page': page, 'page_query': page_query,
        'empty_text': empty_text,
    })


def form_page(request, *, form_class, title, success_url, instance=None,
              form_kwargs=None, on_save=None, after_save=None, success_message='Enregistré avec succès.'):
    kwargs = dict(form_kwargs or {})
    form = form_class(request.POST or None, instance=instance, **kwargs)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        if on_save:
            on_save(obj, form)
        obj.save()
        form.save_m2m()
        if after_save:
            after_save(obj)
        messages.success(request, success_message)
        return redirect(success_url)
    return render(request, 'crud/form.html', {
        'form': bootstrapify(form), 'title': title, 'back_url': reverse(success_url)})


def delete_page(request, *, model, pk, success_url, label=str, queryset=None):
    obj = get_object_or_404(queryset if queryset is not None else model, pk=pk)
    if request.method == 'POST':
        obj.delete()
        messages.success(request, 'Supprimé.')
        return redirect(success_url)
    return render(request, 'crud/confirm_delete.html', {
        'object_label': label(obj), 'back_url': reverse(success_url)})
