from smtplib import SMTPException

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, render
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from apps.access.mixins import PermissionRequiredMixin
from apps.audit.metadata import changed_fields, status_transition
from apps.audit.services import record
from apps.users.forms import UserCreateForm, UserEditForm
from apps.users.services import ensure_admin_remains, send_invitation

User = get_user_model()


class UserListView(PermissionRequiredMixin, ListView):
    permission_action = "users.manage"
    model = User
    template_name = "users/user_list.html"
    context_object_name = "users"
    queryset = User.objects.order_by("email")


@method_decorator(transaction.atomic, name="dispatch")
class UserCreateView(PermissionRequiredMixin, CreateView):
    permission_action = "users.manage"
    model = User
    context_object_name = "edited_user"
    form_class = UserCreateForm
    template_name = "users/user_form.html"
    success_url = reverse_lazy("user_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["invitation_days"] = settings.PASSWORD_RESET_TIMEOUT // 86400
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        record(
            "user.create", obj=self.object, metadata=changed_fields(*form.changed_data)
        )
        try:
            send_invitation(self.object, self.request)
        except (OSError, SMTPException):
            messages.error(
                self.request,
                _(
                    "User created, but the invitation could not be sent. "
                    "Resend it from the user list."
                ),
            )
        else:
            messages.success(self.request, _("User created and invitation sent."))
        return response


@method_decorator(transaction.atomic, name="dispatch")
class UserUpdateView(PermissionRequiredMixin, UpdateView):
    permission_action = "users.manage"
    model = User
    # The default name ("user") would hide the signed-in user in the layout.
    context_object_name = "edited_user"
    form_class = UserEditForm
    template_name = "users/user_form.html"
    success_url = reverse_lazy("user_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["memberships"] = self.object.project_memberships.select_related(
            "project__client"
        ).order_by("project__client__name", "project__name")
        return context

    def form_valid(self, form):
        changed = changed_fields(*form.changed_data)
        response = super().form_valid(form)
        record("user.update", obj=self.object, metadata=changed)
        messages.success(self.request, _("User updated."))
        return response


@method_decorator(transaction.atomic, name="dispatch")
class UserActiveUpdateView(PermissionRequiredMixin, View):
    permission_action = "users.manage"

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        was_active = user.is_active
        user.is_active = not user.is_active
        action_message = (
            _("User deactivated.") if not user.is_active else _("User activated.")
        )
        try:
            ensure_admin_remains(
                user,
                role=user.role,
                is_active=user.is_active,
            )
        except ValidationError as error:
            user.refresh_from_db()
            return render(
                request,
                "users/_user_row.html",
                {
                    "user": user,
                    "action_message": error.messages[0],
                    "action_error": True,
                },
            )
        user.save(update_fields=["is_active"])
        record(
            "user.activated" if user.is_active else "user.deactivated",
            obj=user,
            metadata=status_transition(
                "active" if was_active else "inactive",
                "active" if user.is_active else "inactive",
            ),
        )
        return render(
            request,
            "users/_user_row.html",
            {"user": user, "action_message": action_message},
        )


class UserResendInvitationView(PermissionRequiredMixin, View):
    permission_action = "users.manage"

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        send_invitation(user, request)
        return render(
            request,
            "users/_user_row.html",
            {"user": user, "action_message": _("Invitation sent.")},
        )
