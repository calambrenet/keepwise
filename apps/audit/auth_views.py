from django.contrib.auth import views as auth_views
from django.db import transaction
from django.utils.decorators import method_decorator

from apps.audit.services import record
from apps.users.forms import PasswordResetForm


@method_decorator(transaction.atomic, name="dispatch")
class PasswordChangeView(auth_views.PasswordChangeView):
    def form_valid(self, form):
        response = super().form_valid(form)
        record("auth.password_changed", actor=self.request.user)
        return response


class PasswordResetView(auth_views.PasswordResetView):
    form_class = PasswordResetForm

    def form_valid(self, form):
        response = super().form_valid(form)
        record("auth.password_reset_requested")
        return response


@method_decorator(transaction.atomic, name="dispatch")
class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    def form_valid(self, form):
        response = super().form_valid(form)
        record("auth.password_reset_completed", actor=self.user)
        return response
