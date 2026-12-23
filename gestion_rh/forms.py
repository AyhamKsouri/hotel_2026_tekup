from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from account.models import ROLE_CHOICES, ROLE_HR, active_hr, hr_taken_message
from gestion_rooms.forms import DateInput

from .models import Contract, Leave, Payslip

User = get_user_model()


class EmployeeAccountForm(forms.ModelForm):
    """Le compte de connexion d'un employé, créé par le RH (ou l'admin) de son hôtel."""
    password = forms.CharField(label='Mot de passe provisoire', required=False,
                               widget=forms.PasswordInput(render_value=False),
                               help_text='À transmettre à l\'employé, qui le changera dans « Mon compte ». '
                                         'Laisser vide pour ne pas le changer.')

    class Meta:
        model = User
        fields = ['prenom', 'nom', 'cin', 'telephone', 'email', 'role', 'hotel']
        labels = {'role': 'Fonction', 'hotel': 'Hôtel'}

    def __init__(self, *args, manager, **kwargs):
        super().__init__(*args, **kwargs)
        self.manager = manager
        roles = manager.manageable_roles()
        self.fields['role'].choices = [c for c in ROLE_CHOICES if c[0] in roles]
        hotels = manager.hr_hotels()
        self.fields['hotel'].queryset = hotels
        self.fields['hotel'].empty_label = None
        if hotels.count() == 1:                     # un RH n'a qu'un hôtel : inutile de le demander
            self.fields['hotel'].initial = hotels.first().pk
            self.fields['hotel'].widget = forms.HiddenInput()

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()

    def clean(self):
        data = super().clean()
        role, hotel = data.get('role'), data.get('hotel')
        if role == ROLE_HR and hotel and (self.instance.is_active or not self.instance.pk):
            other = active_hr(hotel.pk, exclude_pk=self.instance.pk)
            if other:
                self.add_error('role', hr_taken_message(hotel, other))
        pwd = data.get('password')
        if not self.instance.pk and not pwd:
            self.add_error('password', 'Donnez un mot de passe provisoire.')
        if pwd:
            try:
                validate_password(pwd, self.instance)
            except ValidationError as e:
                self.add_error('password', e)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get('password'):
            user.set_password(self.cleaned_data['password'])
        user.is_staff = user.is_superuser = False       # jamais d'accès d'administration depuis ici
        if commit:
            user.save()
        return user


class ContractForm(forms.ModelForm):
    class Meta:
        model = Contract
        fields = ['position', 'contract_type', 'start_date', 'end_date', 'base_salary', 'weekly_hours',
                  'annual_leave_days']
        widgets = {'start_date': DateInput(), 'end_date': DateInput(),
                   'base_salary': forms.NumberInput(attrs={'step': '0.01', 'min': '0'})}


class PayslipForm(forms.ModelForm):
    class Meta:
        model = Payslip
        fields = ['base_salary', 'bonus', 'overtime', 'deductions', 'note']
        widgets = {f: forms.NumberInput(attrs={'step': '0.01', 'min': '0'})
                   for f in ('base_salary', 'bonus', 'overtime', 'deductions')}


class PayForm(forms.Form):
    method = forms.ChoiceField(label='Mode de paiement', choices=Payslip.METHOD_CHOICES)


class LeaveForm(forms.ModelForm):
    """Absence saisie par le RH pour un employé (acceptée d'office)."""
    class Meta:
        model = Leave
        fields = ['user', 'kind', 'start', 'end', 'reason']
        widgets = {'start': DateInput(), 'end': DateInput()}

    def __init__(self, *args, employees, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['user'].queryset = employees.filter(is_active=True)


class MyLeaveForm(forms.ModelForm):
    """Demande de congé faite par l'employé lui-même (à valider par le RH)."""
    class Meta:
        model = Leave
        fields = ['kind', 'start', 'end', 'reason']
        widgets = {'start': DateInput(), 'end': DateInput(),
                   'reason': forms.TextInput(attrs={'placeholder': 'Facultatif'})}
