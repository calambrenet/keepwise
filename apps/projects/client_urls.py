from django.urls import path

from apps.projects.views import ClientCreateView, ClientListView, ClientUpdateView
from apps.search.views import client_search_sources

urlpatterns = [
    path("", ClientListView.as_view(), name="client_list"),
    path("create/", ClientCreateView.as_view(), name="client_create"),
    path("<slug:slug>/edit/", ClientUpdateView.as_view(), name="client_edit"),
    path(
        "<slug:slug>/search-sources/",
        client_search_sources,
        name="client_search_sources",
    ),
]
