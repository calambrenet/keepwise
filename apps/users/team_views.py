from django.db.models import Count
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from apps.panel.mixins import AdminRequiredMixin
from apps.users.models import Team
from apps.users.team_forms import TeamForm


class TeamListView(AdminRequiredMixin, ListView):
    model = Team
    template_name = "users/team_list.html"
    context_object_name = "teams"
    queryset = Team.objects.annotate(member_count=Count("members")).order_by("name")


class TeamCreateView(AdminRequiredMixin, CreateView):
    model = Team
    form_class = TeamForm
    template_name = "users/team_form.html"
    success_url = reverse_lazy("team_list")


class TeamUpdateView(AdminRequiredMixin, UpdateView):
    model = Team
    form_class = TeamForm
    template_name = "users/team_form.html"
    success_url = reverse_lazy("team_list")


class TeamDeleteView(AdminRequiredMixin, DeleteView):
    model = Team
    template_name = "users/team_confirm_delete.html"
    success_url = reverse_lazy("team_list")
