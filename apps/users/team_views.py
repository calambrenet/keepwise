from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from apps.access.mixins import PermissionRequiredMixin
from apps.audit.metadata import changed_fields
from apps.audit.services import record
from apps.users.models import Team
from apps.users.team_forms import TeamForm


class TeamListView(PermissionRequiredMixin, ListView):
    permission_action = "teams.manage"
    model = Team
    template_name = "users/team_list.html"
    context_object_name = "teams"
    queryset = Team.objects.annotate(member_count=Count("members")).order_by("name")


@method_decorator(transaction.atomic, name="dispatch")
class TeamCreateView(PermissionRequiredMixin, CreateView):
    permission_action = "teams.manage"
    model = Team
    form_class = TeamForm
    template_name = "users/team_form.html"
    success_url = reverse_lazy("team_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        record(
            "team.create", obj=self.object, metadata=changed_fields(*form.changed_data)
        )
        messages.success(self.request, _("Team created."))
        return response


@method_decorator(transaction.atomic, name="dispatch")
class TeamUpdateView(PermissionRequiredMixin, UpdateView):
    permission_action = "teams.manage"
    model = Team
    form_class = TeamForm
    template_name = "users/team_form.html"
    success_url = reverse_lazy("team_list")

    def form_valid(self, form):
        changed = changed_fields(*form.changed_data)
        response = super().form_valid(form)
        record("team.update", obj=self.object, metadata=changed)
        messages.success(self.request, _("Team updated."))
        return response


@method_decorator(transaction.atomic, name="dispatch")
class TeamDeleteView(PermissionRequiredMixin, DeleteView):
    permission_action = "teams.manage"
    model = Team
    template_name = "users/team_confirm_delete.html"
    success_url = reverse_lazy("team_list")

    def form_valid(self, form):
        record("team.delete", obj=self.object)
        response = super().form_valid(form)
        messages.success(self.request, _("Team deleted."))
        return response
