from django.urls import path

from apps.context import views

urlpatterns = [
    path(
        "<slug:client_slug>/<slug:project_slug>/rules/create/",
        views.project_rule_create,
        name="project_rule_create",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/decisions/",
        views.decision_list,
        name="project_decisions",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/decisions/create/",
        views.decision_create,
        name="decision_create",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/context/",
        views.project_context_preview,
        name="project_context_preview",
    ),
    path(
        "<slug:client_slug>/<slug:project_slug>/agents.md",
        views.project_agents_md,
        name="project_agents_md",
    ),
]
