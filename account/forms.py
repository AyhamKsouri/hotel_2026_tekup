from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import (ROLE_ADMIN, ROLE_CHOICES, ROLE_CLIENT, ROLE_HR, STAFF_ROLES, active_hr, cin_validator,
                     hr_taken_message)

User = get_user_model()


class PasswordPairMixin(forms.Form):
    password1 = forms.CharField(label='Mot de passe', widget=forms.PasswordInput)
    password2 = forms.CharField(label='Confirmer le mot de passe', widget=forms.PasswordInput)

    def clean(self):
        data = super().clean()
        p1, p2 = data.get('password1'), data.get('password2')
        if p1 and p2:
            if p1 != p2:
                self.add_error('password2', 'Les deux mots de passe ne correspondent pas.')
            else:
                try:
                    validate_password(p1, getattr(self, 'instance', None))
                except ValidationError as e:
                    self.add_error('password1', e)
        return data


class SignupForm(PasswordPairMixin, forms.ModelForm):
    """Inscription publique : uniquement des comptes CLIENT.
    Les employés et les administrateurs sont créés depuis l'espace administrateur."""

    class Meta:
        model = User
        fields = ['prenom', 'nom', 'cin', 'telephone', 'email']
        labels = {'email': 'E-mail'}

    field_order = ['prenom', 'nom', 'cin', 'telephone', 'email', 'password1', 'password2']

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = ROLE_CLIENT
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
        return user


PROFESSION_CHOICES = [('receptionist', 'Réceptionniste'), ('chef', 'Chef cuisinier / cuisine'),
                      ('cleaner', 'Agent de ménage / gouvernante'), ('rh', 'Ressources humaines')]


class StaffSignupForm(SignupForm):
    """Inscription d'un professionnel de l'hôtellerie. Le métier choisi n'ouvre AUCUN accès : sans hôtel,
    le compte ne voit que les offres d'emploi, jusqu'à ce qu'un hôtel l'embauche."""
    profession = forms.ChoiceField(label='Votre métier', choices=PROFESSION_CHOICES, widget=forms.RadioSelect)
    city = forms.CharField(label='Ville', max_length=80, required=False)

    field_order = ['profession', 'prenom', 'nom', 'cin', 'telephone', 'email', 'city', 'password1', 'password2']

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data['profession']
        user.hotel = None
        user.is_staff = user.is_superuser = False
        if commit:
            user.save()
            from gestion_rh.models import StaffProfile
            StaffProfile.objects.create(user=user, city=self.cleaned_data.get('city', ''))
        return user


class OwnerSignupForm(SignupForm):
    """Inscription d'un propriétaire : il crée ensuite son hôtel, qui reste invisible tant que le
    super-administrateur ne l'a pas validé."""

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = ROLE_ADMIN
        user.is_staff = user.is_superuser = False      # aucun accès à /django-admin/
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    """« Mon compte » : nom et téléphone. E-mail et CIN servent à la connexion : non modifiables ici."""
    class Meta:
        model = User
        fields = ['prenom', 'nom', 'telephone']


class LoginForm(forms.Form):
    identifier = forms.CharField(label='E-mail ou CIN', widget=forms.TextInput(attrs={'autocomplete': 'username'}))
    password = forms.CharField(label='Mot de passe',
                               widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}))


class ResetStep1Form(forms.Form):
    cin = forms.CharField(label='CIN', validators=[cin_validator],
                          widget=forms.TextInput(attrs={'inputmode': 'numeric', 'maxlength': '8'}))
    email = forms.EmailField(label='E-mail')


class ResetStep2Form(forms.Form):
    code = forms.RegexField(r'^\d{6}$', label='Code à 6 chiffres', max_length=6,
                            error_messages={'invalid': 'Le code contient exactement 6 chiffres.'},
                            widget=forms.TextInput(attrs={
                                'inputmode': 'numeric', 'autocomplete': 'one-time-code',
                                'maxlength': '6', 'pattern': '[0-9]{6}', 'autofocus': True,
                                'class': 'otp-input'}))


class ResetStep3Form(PasswordPairMixin):
    pass


class UserAdminForm(forms.ModelForm):
    """Création / modification d'un utilisateur par l'administrateur."""
    password = forms.CharField(
        label='Mot de passe', widget=forms.PasswordInput(render_value=False), required=False,
        help_text='Laisser vide pour ne pas le changer (obligatoire à la création).')

    class Meta:
        model = User
        fields = ['cin', 'nom', 'prenom', 'telephone', 'email', 'role', 'hotel', 'is_active']

    def __init__(self, *args, admin=None, **kwargs):
        super().__init__(*args, **kwargs)
        from django.db.models import Q
        from gestion_hotel.models import Hotel
        self.admin = admin
        # le personnel n'est rattaché qu'à l'un des hôtels terminés que CET admin dirige
        qs = Hotel.objects.filter(completed_step__gte=3)
        if admin is not None and not admin.is_superuser:
            keep = Q(owner=admin) | (Q(pk=self.instance.hotel_id) if self.instance.hotel_id else Q())
            qs = qs.filter(keep)
        self.fields['hotel'].queryset = qs
        self.fields['hotel'].required = False
        self.fields['hotel'].empty_label = '— Aucun —'
        self.fields['hotel'].label = 'Hôtel'
        self.fields['hotel'].help_text = 'Obligatoire pour le personnel (réception, cuisine, ménage).'
        # seul un super-administrateur peut créer ou nommer un administrateur
        # un administrateur ordinaire gère son PERSONNEL ; les clients s'inscrivent eux-mêmes
        if admin is not None and not admin.is_superuser and self.instance.role != ROLE_ADMIN:
            self.fields['role'].choices = [c for c in ROLE_CHOICES if c[0] in STAFF_ROLES]

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()

    def clean(self):
        data = super().clean()
        if data.get('role') in STAFF_ROLES and not data.get('hotel'):
            self.add_error('hotel', "Choisissez l'hôtel où travaille cet employé.")
        hotel = data.get('hotel')
        if data.get('role') == ROLE_HR and hotel and data.get('is_active', True):
            other = active_hr(hotel.pk, exclude_pk=self.instance.pk)
            if other:
                self.add_error('role', hr_taken_message(hotel, other))
        pwd = data.get('password')
        if not self.instance.pk and not pwd:
            self.add_error('password', 'Mot de passe obligatoire.')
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
        # accès à /django-admin/ pour les administrateurs, mais jamais de super-utilisateur créé ici
        user.is_staff = (user.role == ROLE_ADMIN)
        if user.role != ROLE_ADMIN:
            user.is_superuser = False
        if user.role not in STAFF_ROLES:
            user.hotel = None          # seul le personnel est rattaché à un hôtel
        if commit:
            user.save()
        return user
