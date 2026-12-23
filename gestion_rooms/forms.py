from django import forms
from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator

from account.models import ROLE_CLEANER, ROLE_RECEPTIONIST

from .models import CleaningTask, Invoice, Reservation, Room

User = get_user_model()


class DateInput(forms.DateInput):
    input_type = 'date'

    def __init__(self, **kw):
        super().__init__(format='%Y-%m-%d', **kw)


class DateTimeInput(forms.DateTimeInput):
    input_type = 'datetime-local'

    def __init__(self, **kw):
        super().__init__(format='%Y-%m-%dT%H:%M', **kw)


class RoomForm(forms.ModelForm):
    """Une chambre précise. Son prix n'est pas saisi ici : c'est celui de son type dans l'hôtel
    (le même que celui payé en ligne), réglé dans la fiche de l'hôtel."""
    class Meta:
        model = Room
        fields = ['hotel', 'number', 'category', 'capacity', 'status', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from gestion_hotel.models import Hotel
        qs = Hotel.objects.filter(completed_step__gte=3)
        if user is not None and not user.is_superuser:
            qs = qs.filter(owner=user)
        self.fields['hotel'].queryset = qs
        self.fields['hotel'].empty_label = None
        self.fields['category'].label = 'Type de chambre'

    def clean_number(self):
        return self.cleaned_data['number'].strip().upper()

    def clean(self):
        data = super().clean()
        hotel, cat = data.get('hotel'), data.get('category')
        if hotel and cat and not getattr(hotel, f'price_{cat}'):
            self.add_error('category', f'{hotel.name} n\'a pas encore de prix pour ce type de chambre : '
                                       'réglez-le d\'abord dans la fiche de l\'hôtel (onglet Chambres).')
        if hotel and data.get('number') and Room.objects.filter(hotel=hotel, number=data['number']) \
                .exclude(pk=self.instance.pk).exists():
            self.add_error('number', 'Ce numéro existe déjà dans cet hôtel.')
        return data


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['reservation', 'amount', 'status', 'method']

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Reservation.objects.exclude(status__in=[Reservation.CANCELLED, Reservation.REFUSED])
        if user is not None and user.role == ROLE_RECEPTIONIST:
            qs = qs.filter(room__hotel_id=user.hotel_id)
        if not self.instance.pk:                      # une seule facture par réservation
            qs = qs.filter(invoice__isnull=True)
        self.fields['reservation'].queryset = qs
        self.fields['amount'].validators.append(MinValueValidator(0))

    def clean(self):
        data = super().clean()
        if data.get('status') == Invoice.PAID and not data.get('method'):
            self.add_error('method', 'Indiquez le mode de paiement pour une facture payée.')
        return data


class CleaningTaskForm(forms.ModelForm):
    class Meta:
        model = CleaningTask
        fields = ['room', 'assigned_to', 'scheduled_for', 'note']
        widgets = {'scheduled_for': DateTimeInput()}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        cleaners = User.objects.filter(role=ROLE_CLEANER, is_active=True)
        if user is not None and user.role == ROLE_RECEPTIONIST:   # uniquement SON hôtel
            self.fields['room'].queryset = Room.objects.filter(hotel_id=user.hotel_id)
            cleaners = cleaners.filter(hotel_id=user.hotel_id)
        elif user is not None and not user.is_superuser:
            self.fields['room'].queryset = Room.objects.filter(hotel__owner=user)
            cleaners = cleaners.filter(hotel__owner=user)
        from gestion_rh.models import on_leave_ids
        self.fields['assigned_to'].queryset = cleaners.exclude(pk__in=on_leave_ids())   # pas les absents
        self.fields['assigned_to'].required = False
        self.fields['assigned_to'].empty_label = 'Tous les agents'
