"""
URL configuration for keepwise project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib.auth.decorators import login_not_required
from django.urls import include, path
from django.views.i18n import set_language

from apps.audit.auth_views import (
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from apps.panel.views import home
from apps.search.views import search_engine_status
from apps.tokens.views import me as token_me

urlpatterns = [
    path("", home, name="home"),
    path("api/v1/me", token_me, name="token_me"),
    path(
        "accounts/password_reset/",
        PasswordResetView.as_view(),
        name="password_reset",
    ),
    path(
        "accounts/password_change/",
        PasswordChangeView.as_view(),
        name="password_change",
    ),
    path(
        "accounts/reset/<uidb64>/<token>/",
        PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path("accounts/", include("django.contrib.auth.urls")),
    path("i18n/setlang/", login_not_required(set_language), name="set_language"),
    path("clients/", include("apps.projects.client_urls")),
    path("projects/", include("apps.projects.project_urls")),
    path("projects/", include("apps.context.project_urls")),
    path("rules/", include("apps.context.urls")),
    path("teams/", include("apps.users.team_urls")),
    path("users/", include("apps.users.urls")),
    path("", include("apps.tokens.urls")),
    path("connect/", include("apps.mcp.urls")),
    path("audit/", include("apps.audit.urls")),
    path("search/status/", search_engine_status, name="search_engine_status"),
]
