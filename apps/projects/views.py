from django.shortcuts import get_object_or_404, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.access.mixins import PermissionRequiredMixin
from apps.access.policy import can, visible_projects
from apps.projects.forms import (
    ClientForm,
    MembershipForm,
    MembershipRoleForm,
    ProjectForm,
    RepositoryForm,
)
from apps.projects.models import Client, Membership, Project, Repository


class ClientListView(PermissionRequiredMixin, ListView):
    permission_action = "clients.manage"
    model = Client
    template_name = "projects/client_list.html"
    context_object_name = "clients"
    queryset = Client.objects.order_by("name")


class ClientCreateView(PermissionRequiredMixin, CreateView):
    permission_action = "clients.manage"
    model = Client
    form_class = ClientForm
    template_name = "projects/client_form.html"
    success_url = reverse_lazy("client_list")


class ClientUpdateView(PermissionRequiredMixin, UpdateView):
    permission_action = "clients.manage"
    model = Client
    form_class = ClientForm
    template_name = "projects/client_form.html"
    success_url = reverse_lazy("client_list")


class ProjectListView(ListView):
    template_name = "projects/project_list.html"
    context_object_name = "projects"

    def get_queryset(self):
        return (
            visible_projects(self.request.user)
            .select_related("client")
            .order_by("client__name", "name")
        )


def members_context(project, member_form=None):
    return {
        "memberships": project.memberships.select_related("user").order_by(
            "user__email"
        ),
        "member_form": member_form,
    }


def repositories_context(project, repository_form=None):
    return {
        "repositories": project.repositories.order_by("url"),
        "repository_form": repository_form,
    }


class ProjectDetailView(DetailView):
    template_name = "projects/project_detail.html"
    context_object_name = "project"

    def get_queryset(self):
        return visible_projects(self.request.user).select_related("client")

    def get_object(self, queryset=None):
        return get_object_or_404(
            self.get_queryset(),
            client__slug=self.kwargs["client_slug"],
            slug=self.kwargs["project_slug"],
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        member_form = None
        repository_form = None
        if can(self.request.user, "project.manage_members", self.object):
            member_form = MembershipForm(project=self.object)
            repository_form = RepositoryForm()
        context.update(members_context(self.object, member_form))
        context.update(repositories_context(self.object, repository_form))
        return context


class ProjectFormContextMixin:
    """Client slugs let the form preview the project identifier while typing."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["client_slugs"] = dict(Client.objects.values_list("pk", "slug"))
        return context


class ProjectCreateView(PermissionRequiredMixin, ProjectFormContextMixin, CreateView):
    permission_action = "projects.create"
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def get_success_url(self):
        return reverse(
            "project_detail",
            kwargs={
                "client_slug": self.object.client.slug,
                "project_slug": self.object.slug,
            },
        )


class ProjectUpdateView(PermissionRequiredMixin, ProjectFormContextMixin, UpdateView):
    permission_action = "project.edit"
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def get_object(self, queryset=None):
        return get_object_or_404(
            Project.objects.select_related("client"),
            client__slug=self.kwargs["client_slug"],
            slug=self.kwargs["project_slug"],
        )

    def get_permission_object(self):
        return get_object_or_404(
            visible_projects(self.request.user),
            client__slug=self.kwargs["client_slug"],
            slug=self.kwargs["project_slug"],
        )

    def get_success_url(self):
        return reverse(
            "project_detail",
            kwargs={
                "client_slug": self.object.client.slug,
                "project_slug": self.object.slug,
            },
        )


def get_action_project(client_slug, project_slug):
    return get_object_or_404(
        Project.objects.select_related("client"),
        client__slug=client_slug,
        slug=project_slug,
    )


class ProjectActionPermissionMixin(PermissionRequiredMixin):
    def get_permission_object(self):
        return get_object_or_404(
            visible_projects(self.request.user),
            client__slug=self.kwargs["client_slug"],
            slug=self.kwargs["project_slug"],
        )


def render_members(request, project, member_form):
    return render(
        request,
        "projects/_members.html",
        {"project": project, **members_context(project, member_form)},
    )


def render_repositories(request, project, repository_form):
    return render(
        request,
        "projects/_repositories.html",
        {"project": project, **repositories_context(project, repository_form)},
    )


class MemberAddView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_members"

    def post(self, request, client_slug, project_slug):
        project = get_action_project(client_slug, project_slug)
        form = MembershipForm(request.POST, project=project)
        if form.is_valid():
            membership = form.save(commit=False)
            membership.project = project
            membership.save()
            form = MembershipForm(project=project)
        return render_members(request, project, form)


class MemberRoleUpdateView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_members"

    def post(self, request, client_slug, project_slug, pk):
        project = get_action_project(client_slug, project_slug)
        membership = get_object_or_404(Membership, pk=pk, project=project)
        form = MembershipRoleForm(request.POST, instance=membership)
        if form.is_valid():
            form.save()
        return render_members(request, project, MembershipForm(project=project))


class MemberRemoveView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_members"

    def post(self, request, client_slug, project_slug, pk):
        project = get_action_project(client_slug, project_slug)
        membership = get_object_or_404(Membership, pk=pk, project=project)
        membership.delete()
        return render_members(request, project, MembershipForm(project=project))


class RepositoryAddView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_repositories"

    def post(self, request, client_slug, project_slug):
        project = get_action_project(client_slug, project_slug)
        form = RepositoryForm(request.POST)
        if form.is_valid():
            repository = form.save(commit=False)
            repository.project = project
            repository.save()
            form = RepositoryForm()
        return render_repositories(request, project, form)


class RepositoryRemoveView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_repositories"

    def post(self, request, client_slug, project_slug, pk):
        project = get_action_project(client_slug, project_slug)
        repository = get_object_or_404(Repository, pk=pk, project=project)
        repository.delete()
        return render_repositories(request, project, RepositoryForm())
