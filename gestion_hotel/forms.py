from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator

from gestion_rooms.forms import DateTimeInput

from .models import Event


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ['hotel', 'title', 'category', 'image', 'description', 'start', 'end', 'location', 'capacity',
                  'price']
        labels = {'price': 'Prix par personne (TND)', 'capacity': 'Places'}
        help_texts = {'price': '0 = entrée libre pour les clients.',
                      'image': 'Une belle photo ou l\'affiche : c\'est ce qui donne envie de venir.'}
        widgets = {'start': DateTimeInput(), 'end': DateTimeInput(),
                   'image': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
                   'description': forms.Textarea(attrs={'rows': 4, 'placeholder':
                                                        'Programme, ambiance, tenue, ce qui est compris…'})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from .models import Hotel
        from .hotel_forms import validate_image_size
        self.fields['price'].validators.append(MinValueValidator(0))
        self.fields['image'].validators.append(validate_image_size)
        hotels = Hotel.objects.filter(completed_step__gte=3)
        if user is not None and not user.is_superuser:
            hotels = hotels.filter(owner=user)
        self.fields['hotel'].queryset = hotels
        self.fields['hotel'].required = True
        self.fields['hotel'].empty_label = None

    def clean(self):
        data = super().clean()
        if data.get('start') and data.get('end') and data['end'] <= data['start']:
            raise ValidationError('La fin doit être après le début.')
        return data
