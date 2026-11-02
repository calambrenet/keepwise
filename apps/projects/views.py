from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, render
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.access.mixins import PermissionRequiredMixin
from apps.access.policy import can, visible_projects
from apps.audit.metadata import changed_fields, status_transition
from apps.audit.services import record
from apps.projects.forms import (
    ClientForm,
    MembershipForm,
    MembershipRoleForm,
    ProjectForm,
    RepositoryForm,
)
from apps.projects.models import Client, Membership, Project, Repository
from apps.search.services import effective_collections


class ClientListView(PermissionRequiredMixin, ListView):
    permission_action = "clients.manage"
    model = Client
    template_name = "projects/client_list.html"
    context_object_name = "clients"
    queryset = Client.objects.order_by("name")


@method_decorator(transaction.atomic, name="dispatch")
class ClientCreateView(PermissionRequiredMixin, CreateView):
    permission_action = "clients.manage"
    model = Client
    form_class = ClientForm
    template_name = "projects/client_form.html"
    success_url = reverse_lazy("client_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        record(
            "client.create",
            obj=self.object,
            metadata=changed_fields(*form.changed_data),
        )
        messages.success(self.request, _("Client created."))
        return response


@method_decorator(transaction.atomic, name="dispatch")
class ClientUpdateView(PermissionRequiredMixin, UpdateView):
    permission_action = "clients.manage"
    model = Client
    form_class = ClientForm
    template_name = "projects/client_form.html"
    success_url = reverse_lazy("client_list")

    def form_valid(self, form):
        changed = changed_fields(*form.changed_data)
        response = super().form_valid(form)
        record("client.update", obj=self.object, metadata=changed)
        messages.success(self.request, _("Client updated."))
        return response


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
        context["effective_search_collections"] = effective_collections(self.object)
        context["has_ingestion_target"] = bool(self.object.ingestion_target)
        return context


class ProjectFormContextMixin:
    """Client slugs let the form preview the project identifier while typing."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["client_slugs"] = dict(Client.objects.values_list("pk", "slug"))
        return context


@method_decorator(transaction.atomic, name="dispatch")
class ProjectCreateView(PermissionRequiredMixin, ProjectFormContextMixin, CreateView):
    permission_action = "projects.create"
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        record(
            "project.create",
            obj=self.object,
            metadata=changed_fields(*form.changed_data),
        )
        messages.success(self.request, _("Project created."))
        return response

    def get_success_url(self):
        return reverse(
            "project_detail",
            kwargs={
                "client_slug": self.object.client.slug,
                "project_slug": self.object.slug,
            },
        )


@method_decorator(transaction.atomic, name="dispatch")
class ProjectUpdateView(PermissionRequiredMixin, ProjectFormContextMixin, UpdateView):
    permission_action = "project.edit"
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def form_valid(self, form):
        changed = changed_fields(*form.changed_data)
        response = super().form_valid(form)
        record("project.update", obj=self.object, metadata=changed)
        messages.success(self.request, _("Project updated."))
        return response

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


def render_members(request, project, member_form, action_message=None):
    return render(
        request,
        "projects/_members.html",
        {
            "project": project,
            **members_context(project, member_form),
            "action_message": action_message,
        },
    )


def render_repositories(request, project, repository_form, action_message=None):
    return render(
        request,
        "projects/_repositories.html",
        {
            "project": project,
            **repositories_context(project, repository_form),
            "action_message": action_message,
        },
    )


class MemberAddView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_members"

    @transaction.atomic
    def post(self, request, client_slug, project_slug):
        project = get_action_project(client_slug, project_slug)
        form = MembershipForm(request.POST, project=project)
        action_message = None
        if form.is_valid():
            membership = form.save(commit=False)
            membership.project = project
            membership.save()
            record(
                "membership.add",
                obj=membership,
                project=project,
                metadata={"user_id": membership.user_id, "role": membership.role},
            )
            form = MembershipForm(project=project)
            action_message = _("Member added.")
        return render_members(request, project, form, action_message)


class MemberRoleUpdateView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_members"

    @transaction.atomic
    def post(self, request, client_slug, project_slug, pk):
        project = get_action_project(client_slug, project_slug)
        membership = get_object_or_404(Membership, pk=pk, project=project)
        previous_role = membership.role
        form = MembershipRoleForm(request.POST, instance=membership)
        action_message = None
        if form.is_valid():
            form.save()
            record(
                "membership.role_changed",
                obj=membership,
                project=project,
                metadata=status_transition(previous_role, membership.role),
            )
            action_message = _("Member role updated.")
        return render_members(
            request, project, MembershipForm(project=project), action_message
        )


class MemberRemoveView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_members"

    @transaction.atomic
    def post(self, request, client_slug, project_slug, pk):
        project = get_action_project(client_slug, project_slug)
        membership = get_object_or_404(Membership, pk=pk, project=project)
        record(
            "membership.remove",
            obj=membership,
            project=project,
            metadata={"user_id": membership.user_id},
        )
        membership.delete()
        return render_members(
            request,
            project,
            MembershipForm(project=project),
            _("Member removed."),
        )


class RepositoryAddView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_repositories"

    @transaction.atomic
    def post(self, request, client_slug, project_slug):
        project = get_action_project(client_slug, project_slug)
        form = RepositoryForm(request.POST)
        action_message = None
        if form.is_valid():
            repository = form.save(commit=False)
            repository.project = project
            repository.save()
            record(
                "repository.add",
                obj=repository,
                project=project,
                metadata=changed_fields(*form.changed_data),
            )
            form = RepositoryForm()
            action_message = _("Repository added.")
        return render_repositories(request, project, form, action_message)


class RepositoryRemoveView(ProjectActionPermissionMixin, View):
    permission_action = "project.manage_repositories"

    @transaction.atomic
    def post(self, request, client_slug, project_slug, pk):
        project = get_action_project(client_slug, project_slug)
        repository = get_object_or_404(Repository, pk=pk, project=project)
        record("repository.remove", obj=repository, project=project)
        repository.delete()
        return render_repositories(
            request, project, RepositoryForm(), _("Repository removed.")
        )
