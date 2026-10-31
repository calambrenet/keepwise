from django.urls import path

from apps.users.team_views import (
    TeamCreateView,
    TeamDeleteView,
    TeamListView,
    TeamUpdateView,
)

urlpatterns = [
    path("", TeamListView.as_view(), name="team_list"),
    path("create/", TeamCreateView.as_view(), name="team_create"),
    path("<int:pk>/edit/", TeamUpdateView.as_view(), name="team_edit"),
    path("<int:pk>/delete/", TeamDeleteView.as_view(), name="team_delete"),
]
