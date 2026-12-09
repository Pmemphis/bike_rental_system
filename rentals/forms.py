from decimal import Decimal
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from .models import Bike, Rental


class StaffAccountCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ('username', 'first_name', 'last_name', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].required = False
        self.fields['first_name'].required = False
        self.fields['last_name'].required = False
        for name, field in self.fields.items():
            field.widget.attrs.update({'class': 'form-control'})


class StaffAuthenticationForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError('This sign-in is for authorized staff accounts only.', code='staff_required')


class StaffCheckoutForm(forms.ModelForm):
    bike = forms.ModelChoiceField(queryset=Bike.objects.none(), empty_label='Select an available bike')

    class Meta:
        model = Rental
        fields = ('rider_name', 'rider_phone', 'bike', 'national_id', 'registration_number', 'documents_received')
        labels = {
            'rider_name': 'Customer full name',
            'rider_phone': 'Customer M-Pesa phone',
            'national_id': 'National ID number',
            'registration_number': 'Customer registration/reference number',
            'documents_received': 'Documents physically held',
        }
        widgets = {
            'documents_received': forms.Textarea(attrs={'rows': 2, 'placeholder': 'List each physical document held'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['bike'].queryset = Bike.objects.filter(is_available=True, needs_maintenance=False).order_by('bike_number')
        self.fields['documents_received'].required = True
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean_rider_phone(self):
        phone = self.cleaned_data['rider_phone'].strip().replace(' ', '').replace('-', '')
        if phone.startswith('+'):
            phone = phone[1:]
        if phone.startswith('0'):
            phone = '254' + phone[1:]
        if not phone.isdigit() or len(phone) not in (12,):
            raise forms.ValidationError('Enter a Kenyan M-Pesa number, for example 0712345678.')
        if not phone.startswith('254'):
            raise forms.ValidationError('The STK Push number must be a Kenyan mobile number.')
        return phone

    def clean(self):
        cleaned = super().clean()
        bike = cleaned.get('bike')
        if bike and (not bike.is_available or bike.needs_maintenance):
            self.add_error('bike', 'That bike is no longer available. Choose another bike.')
        return cleaned


class DiscountForm(forms.Form):
    amount_to_pay = forms.DecimalField(
        min_value=Decimal('0'), max_digits=10, decimal_places=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '1'}),
    )
    payment_phone = forms.CharField(
        max_length=20, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '0712345678'}),
    )

    def clean_payment_phone(self):
        phone = self.cleaned_data.get('payment_phone', '').strip().replace(' ', '').replace('-', '')
        if not phone:
            return phone
        if phone.startswith('+'):
            phone = phone[1:]
        if phone.startswith('0'):
            phone = '254' + phone[1:]
        if not phone.isdigit() or len(phone) != 12 or not phone.startswith('254'):
            raise forms.ValidationError('Enter a Kenyan M-Pesa number, for example 0712345678.')
        return phone


class AdminBikeForm(forms.ModelForm):
    class Meta:
        model = Bike
        fields = ('bike_number',)
        labels = {'bike_number': 'Bike number'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['bike_number'].widget.attrs.update({'class': 'form-control', 'placeholder': 'BK-007'})
