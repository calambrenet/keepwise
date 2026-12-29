from django.urls import path

from apps.mcp import views

urlpatterns = [
    path("", views.connect, name="mcp_connect"),
]
