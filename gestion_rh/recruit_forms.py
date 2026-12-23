from datetime import timedelta

from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from account.models import ROLE_CHOICES, ROLE_HR, active_hr, hr_taken_message
from account.storage import validate_private_doc
from gestion_hotel.hotel_forms import validate_image_size
from gestion_rooms.forms import DateInput, DateTimeInput

from .models import Application, Experience, JobOffer, JobProposal, StaffProfile
from .recruitment import recruitable_roles, recruiter_hotels


class StaffProfileForm(forms.ModelForm):
    class Meta:
        model = StaffProfile
        fields = ['headline', 'city', 'mobile', 'available_from', 'years_experience', 'desired_salary', 'languages',
                  'skills', 'about', 'photo', 'cv', 'open_to_work']
        widgets = {'available_from': DateInput(), 'about': forms.Textarea(attrs={'rows': 4}),
                   'photo': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
                   'cv': forms.FileInput(attrs={'accept': 'application/pdf'})}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields['photo'].validators.append(validate_image_size)
        self.fields['cv'].validators.append(validate_private_doc)
        for name in ('mobile', 'open_to_work'):
            self.fields[name].widget.attrs['class'] = 'form-check-input'

    def clean_cv(self):
        f = self.cleaned_data.get('cv')
        if f and hasattr(f, 'name') and not f.name.lower().endswith('.pdf'):
            raise forms.ValidationError('Le CV doit être un fichier PDF.')
        return f


class ExperienceForm(forms.ModelForm):
    class Meta:
        model = Experience
        fields = ['title', 'employer', 'city', 'start', 'end', 'description']
        widgets = {'start': DateInput(), 'end': DateInput()}

    def clean(self):
        data = super().clean()
        if data.get('start') and data.get('end') and data['end'] < data['start']:
            self.add_error('end', 'La fin doit être après le début.')
        return data


ExperienceFormSet = inlineformset_factory(StaffProfile, Experience, form=ExperienceForm, extra=1, can_delete=True,
                                          max_num=15)


class JobOfferForm(forms.ModelForm):
    class Meta:
        model = JobOffer
        fields = ['hotel', 'role', 'title', 'contract_type', 'salary_min', 'salary_max', 'positions', 'start_date',
                  'deadline', 'description', 'requirements', 'status']
        widgets = {'start_date': DateInput(), 'deadline': DateInput(),
                   'description': forms.Textarea(attrs={'rows': 5, 'placeholder':
                                                        'Missions, horaires, équipe, avantages (logé, nourri…)'}),
                   'requirements': forms.Textarea(attrs={'rows': 3, 'placeholder':
                                                         'Expérience, langues, diplômes souhaités'})}

    def __init__(self, *a, recruiter, **kw):
        super().__init__(*a, **kw)
        self.fields['hotel'].queryset = recruiter_hotels(recruiter)
        self.fields['hotel'].empty_label = None
        roles = recruitable_roles(recruiter)
        self.fields['role'] = forms.ChoiceField(label='Métier', choices=[c for c in ROLE_CHOICES if c[0] in roles])
        self.fields['status'].choices = [c for c in JobOffer.STATUS_CHOICES if c[0] != JobOffer.FILLED]

    def clean(self):
        data = super().clean()
        status = data.get('status') or self.instance.status
        if data.get('role') == ROLE_HR and status in (JobOffer.OPEN, JobOffer.DRAFT):
            hotel = data.get('hotel')
            other = active_hr(hotel.pk) if hotel else None
            if other:
                self.add_error('role', hr_taken_message(hotel, other))
            if (data.get('positions') or 1) > 1:
                self.add_error('positions', 'Un seul RH par hôtel : une annonce de RH n\'a qu\'un poste.')
        return data

    def clean_deadline(self):
        d = self.cleaned_data.get('deadline')
        if d and d < timezone.localdate() and not self.instance.pk:
            raise forms.ValidationError('La date limite est déjà passée.')
        return d


class ApplyForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ['cover_letter']
        widgets = {'cover_letter': forms.Textarea(attrs={
            'rows': 4, 'placeholder': 'En quelques lignes : pourquoi ce poste, vos disponibilités…'})}


class InterviewForm(forms.Form):
    interview_at = forms.DateTimeField(label='Date et heure de l\'entretien', widget=DateTimeInput(),
                                       input_formats=['%Y-%m-%dT%H:%M'])


class ProposalForm(forms.ModelForm):
    class Meta:
        model = JobProposal
        fields = ['hotel', 'position', 'contract_type', 'base_salary', 'weekly_hours', 'start_date', 'end_date',
                  'expires_on', 'message']
        widgets = {'start_date': DateInput(), 'end_date': DateInput(), 'expires_on': DateInput(),
                   'message': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *a, recruiter, **kw):
        super().__init__(*a, **kw)
        self.fields['hotel'].queryset = recruiter_hotels(recruiter)
        self.fields['hotel'].empty_label = None
        if not self.instance.pk:
            self.fields['expires_on'].initial = timezone.localdate() + timedelta(days=7)
            self.fields['start_date'].initial = timezone.localdate() + timedelta(days=14)
