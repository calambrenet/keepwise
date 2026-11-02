from django.urls import path

from apps.projects.views import (
    MemberAddView,
    MemberRemoveView,
    MemberRoleUpdateView,
    ProjectCreateView,
    ProjectDetailView,
    ProjectListView,
    ProjectUpdateView,
    RepositoryAddView,
    RepositoryRemoveView,
)
from apps.search.views import project_search_sources

urlpatterns = [
    path("", ProjectListView.as_view(), name="project_list"),
    path("create/", ProjectCreateView.as_view(), name="project_create"),
    path(
        "<slug:client_slug>/<slug:project_slug>/",
        ProjectDetailView.as_view(),
        name="project_detail",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/edit/",
        ProjectUpdateView.as_view(),
        name="project_edit",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/search-sources/",
        project_search_sources,
        name="project_search_sources",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/members/add/",
        MemberAddView.as_view(),
        name="project_member_add",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/members/<int:pk>/role/",
        MemberRoleUpdateView.as_view(),
        name="project_member_role",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/members/<int:pk>/remove/",
        MemberRemoveView.as_view(),
        name="project_member_remove",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/repositories/add/",
        RepositoryAddView.as_view(),
        name="project_repository_add",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/repositories/<int:pk>/remove/",
        RepositoryRemoveView.as_view(),
        name="project_repository_remove",
    ),
]
