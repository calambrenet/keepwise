from django.urls import path

from apps.context import views

urlpatterns = [
    path("", views.rule_list, name="rule_list"),
    path("create/", views.rule_create, name="rule_create"),
    path("<int:pk>/", views.rule_detail, name="rule_detail"),
    path("<int:pk>/edit/", views.rule_edit, name="rule_edit"),
    path(
        "<int:pk>/approve/",
        views.rule_status,
        {"action": "approve"},
        name="rule_approve",
    ),
    path(
        "<int:pk>/reject/",
        views.rule_status,
        {"action": "reject"},
        name="rule_reject",
    ),
    path(
        "<int:pk>/archive/",
        views.rule_status,
        {"action": "archive"},
        name="rule_archive",
    ),
    path("decisions/<int:pk>/", views.decision_detail, name="decision_detail"),
    path("decisions/<int:pk>/edit/", views.decision_edit, name="decision_edit"),
    path(
        "decisions/<int:pk>/approve/",
        views.decision_action,
        {"action": "approve"},
        name="decision_approve",
    ),
    path(
        "decisions/<int:pk>/reject/",
        views.decision_action,
        {"action": "reject"},
        name="decision_reject",
    ),
]
