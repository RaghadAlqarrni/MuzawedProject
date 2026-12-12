import re

from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator

from .models import ProfileBeneficiary

PHONE_RE = re.compile(r"^\+?[0-9 ]{9,15}$")


class SignUpForm(forms.Form):
    """Shared sign-up validation for food businesses and suppliers."""

    username = forms.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    email = forms.EmailField(max_length=254)
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    contact_info = forms.CharField(max_length=20)
    password = forms.CharField(widget=forms.PasswordInput)

    error_messages_ar = {
        "username_taken": "اسم المستخدم مستخدم من قبل.",
        "email_taken": "يوجد حساب بهذا البريد الإلكتروني. جرّب تسجيل الدخول.",
        "phone": "أدخل رقم جوال صحيحًا، مثل 0501234567.",
    }

    def clean_username(self):
        username = self.cleaned_data["username"]
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(self.error_messages_ar["username_taken"])
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(self.error_messages_ar["email_taken"])
        return email

    def clean_contact_info(self):
        phone = self.cleaned_data["contact_info"].strip()
        if not PHONE_RE.match(phone):
            raise forms.ValidationError(self.error_messages_ar["phone"])
        return phone

    def clean(self):
        data = super().clean()
        if data.get("password"):
            candidate = User(username=data.get("username", ""), email=data.get("email", ""),
                             first_name=data.get("first_name", ""), last_name=data.get("last_name", ""))
            try:
                validate_password(data["password"], user=candidate)
            except forms.ValidationError:
                self.add_error("password", "كلمة المرور ضعيفة: استخدم 8 أحرف على الأقل، وليست أرقامًا فقط، ولا تشبه اسم المستخدم.")
        return data


class BeneficiarySignUpForm(SignUpForm):
    city = forms.ChoiceField(choices=ProfileBeneficiary.CityChoices.choices)


class ProfileUpdateForm(forms.Form):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=254)
    contact_info = forms.CharField(max_length=20)

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("هذا البريد مستخدم في حساب آخر.")
        return email

    def clean_contact_info(self):
        phone = self.cleaned_data["contact_info"].strip()
        if not PHONE_RE.match(phone):
            raise forms.ValidationError("أدخل رقم جوال صحيحًا، مثل 0501234567.")
        return phone
