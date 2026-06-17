from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from accounts.models import ExternalServiceConnection, Plan


class SignupCredentialsForm(forms.Form):
    email = forms.EmailField(label='Email')
    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(render_value=False),
    )
    password2 = forms.CharField(
        label='Confirm password',
        widget=forms.PasswordInput(render_value=False),
    )

    def clean_email(self):
        email = get_user_model().objects.normalize_email(self.cleaned_data['email'])
        if get_user_model().objects.filter(email=email).exists():
            raise ValidationError('An account with this email already exists.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'Passwords do not match.')
        if password1:
            try:
                validate_password(password1)
            except ValidationError as error:
                self.add_error('password1', error)
        return cleaned_data


class SignupPlanForm(forms.Form):
    plan_code = forms.ChoiceField(label='Plan', choices=(), widget=forms.RadioSelect)

    def __init__(self, *args, **kwargs):
        plans = kwargs.pop('plans', None)
        initial_plan = kwargs.pop('initial_plan', None)
        super().__init__(*args, **kwargs)
        queryset = plans or Plan.objects.filter(active=True).order_by('order', 'code')
        self.fields['plan_code'].choices = [
            (plan.code, plan.name) for plan in queryset
        ]
        if initial_plan and not self.is_bound:
            self.fields['plan_code'].initial = initial_plan


class SignupDetailsForm(forms.Form):
    discount_code = forms.CharField(
        label='Discount code',
        required=False,
        help_text='Optional. Enter a charitable or promotional discount code if you have one.',
    )
    organization_name = forms.CharField(
        label='Organization name',
        required=False,
        help_text='Optional. You can change this later in the dashboard.',
    )
    accepts_marketing = forms.BooleanField(
        label='I agree to receive product updates and service communications',
        required=False,
    )
    accepts_terms = forms.BooleanField(
        label='I agree to the terms of service and privacy policy',
        required=True,
    )


class SignupVerifyForm(forms.Form):
    code = forms.CharField(
        label='Verification code',
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            'autocomplete': 'one-time-code',
            'inputmode': 'numeric',
            'pattern': '[0-9]{6}',
        }),
    )

    def clean_code(self):
        code = self.cleaned_data['code'].strip()
        if not code.isdigit() or len(code) != 6:
            raise ValidationError('Enter the 6-digit code from your email.')
        return code


class PasswordResetRequestForm(forms.Form):
    email = forms.EmailField(label='Email')


class PasswordResetPasswordForm(forms.Form):
    password1 = forms.CharField(
        label='New password',
        widget=forms.PasswordInput(render_value=False),
    )
    password2 = forms.CharField(
        label='Confirm new password',
        widget=forms.PasswordInput(render_value=False),
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'Passwords do not match.')
        if password1:
            try:
                validate_password(password1, self.user)
            except ValidationError as error:
                self.add_error('password1', error)
        return cleaned_data


class PeliasConnectionForm(forms.ModelForm):
    api_key = forms.CharField(
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text='Leave blank to keep the current API key.',
    )

    class Meta:
        model = ExternalServiceConnection
        fields = (
            'enabled',
            'base_url',
            'timeout_seconds',
            'notes',
        )
        widgets = {
            'base_url': forms.URLInput(
                attrs={
                    'placeholder': 'https://pelias.example.com',
                }
            ),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }


class MartinConnectionForm(forms.ModelForm):
    api_key = forms.CharField(
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text='Leave blank to keep the current API key.',
    )

    class Meta:
        model = ExternalServiceConnection
        fields = (
            'enabled',
            'base_url',
            'public_prefix',
            'default_tile_source',
            'max_zoom',
            'timeout_seconds',
            'notes',
        )
        widgets = {
            'base_url': forms.URLInput(
                attrs={
                    'placeholder': 'https://martin.example.com',
                }
            ),
            'public_prefix': forms.TextInput(attrs={'placeholder': '/martin'}),
            'default_tile_source': forms.TextInput(
                attrs={'placeholder': 'public.planet_osm_polygon.way'}
            ),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }
