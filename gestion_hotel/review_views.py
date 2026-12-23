"""Vérification des hôtels : le propriétaire envoie son hôtel (photos, position, pièces justificatives),
le super-administrateur vérifie qu'il existe vraiment, puis le valide, demande des modifications ou le refuse.
Tant qu'il n'est pas validé, l'hôtel est invisible des clients et ne peut ni recevoir de réservation ni recruter."""
from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from account.crud import bootstrapify, paginate
from account.decorators import role_required
from account.models import ROLE_ADMIN, Notification
from account.storage import validate_private_doc

from .manage_views import TABS, managed_hotel
from .models import Hotel, HotelDocument

User = get_user_model()


class LocationForm(forms.ModelForm):
    class Meta:
        model = Hotel
        fields = ['latitude', 'longitude']
        widgets = {'latitude': forms.NumberInput(attrs={'step': '0.000001', 'placeholder': '36.400000'}),
                   'longitude': forms.NumberInput(attrs={'step': '0.000001', 'placeholder': '10.600000'})}

    def clean(self):
        data = super().clean()
        lat, lon = data.get('latitude'), data.get('longitude')
        if lat is None or lon is None:
            raise forms.ValidationError('Indiquez la latitude ET la longitude.')
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise forms.ValidationError('Coordonnées impossibles.')
        return data


class DocumentForm(forms.ModelForm):
    class Meta:
        model = HotelDocument
        fields = ['kind', 'file']
        widgets = {'file': forms.FileInput(attrs={'accept': 'application/pdf,image/*'})}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields['file'].validators.append(validate_private_doc)


def _notify(users, message):
    Notification.objects.bulk_create([Notification(user=u, message=message) for u in users if u])


# ================================================================ côté propriétaire
@role_required(ROLE_ADMIN)
def hotel_verify(request, pk):
    hotel = managed_hotel(request, pk)
    if not hotel.is_complete:
        return redirect('hotel_step', pk=hotel.pk, step=hotel.next_step)
    action = request.POST.get('action') if request.method == 'POST' else None
    loc = LocationForm(request.POST if action == 'location' else None, instance=hotel)
    doc = DocumentForm(request.POST if action == 'document' else None,
                       request.FILES if action == 'document' else None)
    if action == 'location' and loc.is_valid():
        loc.save()
        messages.success(request, 'Position enregistrée.')
        return redirect('hotel_verify', pk=hotel.pk)
    if action == 'document' and doc.is_valid():
        d = doc.save(commit=False)
        d.hotel, d.original_name = hotel, doc.cleaned_data['file'].name[:200]
        d.save()
        messages.success(request, 'Document ajouté. Seul le super-administrateur peut le consulter.')
        return redirect('hotel_verify', pk=hotel.pk)
    return render(request, 'hotels/manage_verify.html', {
        'hotel': hotel, 'tab': 'hotel_verify', 'tabs': TABS, 'loc': bootstrapify(loc), 'doc': bootstrapify(doc),
        'checklist': hotel.review_checklist(), 'documents': hotel.documents.all()})


@role_required(ROLE_ADMIN)
@require_POST
def hotel_submit(request, pk):
    hotel = managed_hotel(request, pk)
    missing = [label for done, label in hotel.review_checklist() if not done]
    if not hotel.can_submit_review:
        messages.error(request, 'Cet hôtel ne peut pas être envoyé dans son état actuel.')
    elif missing:
        messages.error(request, 'Il manque encore : ' + ' ; '.join(missing).lower() + '.')
    elif request.user.is_superuser:             # le super-administrateur ne se valide pas lui-même à la main
        hotel.status, hotel.reviewed_at, hotel.reviewed_by = Hotel.APPROVED, timezone.now(), request.user
        hotel.save(update_fields=['status', 'reviewed_at', 'reviewed_by'])
        messages.success(request, 'Hôtel validé et visible des clients.')
    else:
        hotel.status, hotel.submitted_at = Hotel.PENDING, timezone.now()
        hotel.save(update_fields=['status', 'submitted_at'])
        _notify(User.objects.filter(is_superuser=True, is_active=True),
                f'Nouvel hôtel à vérifier : « {hotel.name} » ({hotel.city}), envoyé par {request.user.full_name}.')
        messages.success(request, 'Envoyé ! Le super-administrateur vérifie votre hôtel ; vous serez prévenu.')
    return redirect('hotel_verify', pk=hotel.pk)


@role_required(ROLE_ADMIN)
@require_POST
def hotel_doc_delete(request, pk, doc_pk):
    hotel = managed_hotel(request, pk)
    if hotel.status == Hotel.PENDING:
        messages.error(request, 'Le dossier est en cours de vérification : attendez la réponse.')
        return redirect('hotel_verify', pk=hotel.pk)
    d = get_object_or_404(HotelDocument, pk=doc_pk, hotel=hotel)
    d.file.delete(save=False)
    d.delete()
    messages.success(request, 'Document supprimé.')
    return redirect('hotel_verify', pk=hotel.pk)


@login_required
def hotel_doc(request, doc_pk):
    """Ouvre une pièce justificative : seulement pour le propriétaire de l'hôtel ou le super-administrateur."""
    d = get_object_or_404(HotelDocument.objects.select_related('hotel'), pk=doc_pk)
    if not (request.user.is_superuser or d.hotel.owner_id == request.user.pk):
        raise Http404
    ext = d.file.name.rsplit('.', 1)[-1].lower()
    ctype = {'pdf': 'application/pdf', 'png': 'image/png', 'webp': 'image/webp'}.get(ext, 'image/jpeg')
    return FileResponse(d.file.open('rb'), content_type=ctype, filename=d.original_name or f'document.{ext}')


# ================================================================ côté super-administrateur
def superuser_required(view):
    from functools import wraps

    @wraps(view)
    @login_required
    def inner(request, *a, **kw):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *a, **kw)
    return inner


REVIEW_TABS = [(Hotel.PENDING, 'À vérifier'), (Hotel.CHANGES, 'Modifications demandées'),
               (Hotel.APPROVED, 'Validés'), (Hotel.REJECTED, 'Refusés'), (Hotel.SUSPENDED, 'Suspendus'),
               (Hotel.DRAFT, 'Brouillons')]


@superuser_required
def review_queue(request):
    status = request.GET.get('statut') or Hotel.PENDING
    counts = dict(Hotel.objects.filter(completed_step__gte=3).values_list('status').annotate(n=Count('id')))
    qs = (Hotel.objects.filter(completed_step__gte=3, status=status).select_related('owner')
          .prefetch_related('gallery', 'documents').order_by('submitted_at', 'created_at'))
    page, page_query = paginate(request, qs, 20)
    return render(request, 'hotels/review_queue.html', {
        'page': page, 'page_query': page_query, 'status': status,
        'tabs': [(k, label, counts.get(k, 0)) for k, label in REVIEW_TABS]})


@superuser_required
def review_detail(request, pk):
    hotel = get_object_or_404(Hotel.objects.select_related('owner', 'reviewed_by'), pk=pk, completed_step__gte=3)
    others = Hotel.objects.filter(owner=hotel.owner).exclude(pk=hotel.pk)
    same_place = (Hotel.objects.filter(city__iexact=hotel.city, name__iexact=hotel.name).exclude(pk=hotel.pk)
                  .exists())
    return render(request, 'hotels/review_detail.html', {
        'hotel': hotel, 'documents': hotel.documents.all(), 'gallery': hotel.gallery.all(),
        'types': hotel.room_types(), 'others': others, 'duplicate': same_place,
        'checklist': hotel.review_checklist()})


DECISIONS = {  # décision : (statuts de départ permis, nouveau statut, note obligatoire, message au propriétaire)
    'approve': ((Hotel.PENDING, Hotel.CHANGES, Hotel.REJECTED), Hotel.APPROVED, False,
                'Votre hôtel « {h} » est validé : il est visible des clients et peut recruter.'),
    'changes': ((Hotel.PENDING,), Hotel.CHANGES, True,
                'Votre hôtel « {h} » a besoin de modifications avant validation : {n}'),
    'reject': ((Hotel.PENDING, Hotel.CHANGES), Hotel.REJECTED, True, 'Votre hôtel « {h} » a été refusé : {n}'),
    'suspend': ((Hotel.APPROVED,), Hotel.SUSPENDED, True, 'Votre hôtel « {h} » est suspendu : {n}'),
    'reinstate': ((Hotel.SUSPENDED,), Hotel.APPROVED, False, 'Votre hôtel « {h} » est de nouveau en ligne.'),
}


@superuser_required
@require_POST
def review_decide(request, pk):
    hotel = get_object_or_404(Hotel, pk=pk, completed_step__gte=3)
    decision, note = request.POST.get('decision'), (request.POST.get('note') or '').strip()
    if decision not in DECISIONS:
        raise Http404
    allowed, new_status, need_note, msg = DECISIONS[decision]
    if hotel.status not in allowed:
        messages.error(request, 'Décision impossible dans l\'état actuel de l\'hôtel.')
    elif need_note and not note:
        messages.error(request, 'Expliquez votre décision au propriétaire (message obligatoire).')
    else:
        hotel.status, hotel.review_note = new_status, note
        hotel.reviewed_at, hotel.reviewed_by = timezone.now(), request.user
        hotel.save(update_fields=['status', 'review_note', 'reviewed_at', 'reviewed_by'])
        _notify([hotel.owner], msg.format(h=hotel.name, n=note))
        messages.success(request, f'« {hotel.name} » : {hotel.get_status_display().lower()}.')
        return redirect('review_queue')
    return redirect('review_detail', pk=hotel.pk)
