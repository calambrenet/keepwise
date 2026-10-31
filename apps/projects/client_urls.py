from django.urls import path

from apps.projects.views import ClientCreateView, ClientListView, ClientUpdateView

urlpatterns = [
    path("", ClientListView.as_view(), name="client_list"),
    path("create/", ClientCreateView.as_view(), name="client_create"),
    path("<slug:slug>/edit/", ClientUpdateView.as_view(), name="client_edit"),
]
