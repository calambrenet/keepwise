from django import forms
from django.contrib.auth.forms import PasswordResetForm as DjangoPasswordResetForm
from django.utils.translation import gettext_lazy as _

from apps.users.models import User
from apps.users.services import ensure_admin_remains


class PasswordResetForm(DjangoPasswordResetForm):
    def get_users(self, email):
        return User.objects.filter(
            email__iexact=email,
            is_active=True,
        )


class UserCreateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["email", "first_name", "last_name", "role"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                _("A user with this email address already exists.")
            )
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_unusable_password()
        if commit:
            user.save()
        return user


class UserEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "role"]

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get("role")
        if role and role != self.instance.role:
            ensure_admin_remains(
                self.instance,
                role=role,
                is_active=self.instance.is_active,
            )
        return cleaned_data
