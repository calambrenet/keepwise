from django.contrib.auth import get_user_model
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from apps.projects.models import Client, Project
from apps.users.models import Team


def home(request):
    user = request.user
    if user.is_admin:
        context = {
            "stats": [
                {
                    "label": _("Active projects"),
                    "value": Project.objects.active().count(),
                    "url": reverse("project_list"),
                    "icon": "folder",
                },
                {
                    "label": _("Active clients"),
                    "value": Client.objects.filter(is_active=True).count(),
                    "url": reverse("client_list"),
                    "icon": "building",
                },
                {
                    "label": _("Active users"),
                    "value": get_user_model().objects.filter(is_active=True).count(),
                    "url": reverse("user_list"),
                    "icon": "user",
                },
                {
                    "label": _("Teams"),
                    "value": Team.objects.count(),
                    "url": reverse("team_list"),
                    "icon": "users",
                },
            ]
        }
    else:
        context = {
            "projects": Project.objects.visible_to(user)
            .active()
            .select_related("client")
            .order_by("client__name", "name")
        }
    return render(request, "panel/home.html", context)
