import json

from django.contrib import messages
from django.http import HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.access.policy import can, require
from apps.tokens.authentication import token_required
from apps.tokens.forms import TokenCreateForm
from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token, revoke_token


@token_required("read")
def me(request):
    token = request.access_token
    return JsonResponse(
        {
            "email": request.user.email,
            "role": request.user.role,
            "token": {
                "name": token.name,
                "scope": token.scope,
                "expires_at": token.expires_at,
            },
        }
    )


def token_list(request):
    require(request.user, "tokens.manage_own")
    return render(
        request,
        "tokens/token_list.html",
        {
            "tokens": PersonalAccessToken.objects.filter(user=request.user),
            "show_owner": False,
        },
    )


def token_create(request):
    require(request.user, "tokens.manage_own")
    form = TokenCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        token, raw = create_token(request.user, **form.cleaned_data)
        config_example = json.dumps(
            {
                "mcpServers": {
                    "keepwise": {
                        "url": "https://<your-keepwise-installation>/mcp",
                        "headers": {"Authorization": f"Bearer {raw}"},
                    }
                }
            },
            indent=2,
        )
        response = render(
            request,
            "tokens/token_created.html",
            {"token": token, "raw_token": raw, "config_example": config_example},
        )
        response["Cache-Control"] = "no-store"
        return response

    return render(request, "tokens/token_form.html", {"form": form})


def token_admin_list(request):
    require(request.user, "tokens.manage_all")
    token_status = request.GET.get("status", "")
    tokens = PersonalAccessToken.objects.select_related("user", "revoked_by")
    now = timezone.now()
    if token_status == PersonalAccessToken.Status.ACTIVE:
        tokens = tokens.filter(revoked_at__isnull=True, expires_at__gt=now)
    elif token_status == PersonalAccessToken.Status.EXPIRED:
        tokens = tokens.filter(revoked_at__isnull=True, expires_at__lte=now)
    elif token_status == PersonalAccessToken.Status.REVOKED:
        tokens = tokens.filter(revoked_at__isnull=False)
    else:
        token_status = ""
    return render(
        request,
        "tokens/token_list.html",
        {"tokens": tokens, "show_owner": True, "status_filter": token_status},
    )


def token_revoke(request, pk):
    if request.method not in {"GET", "POST"}:
        return HttpResponseNotAllowed(["GET", "POST"])
    can_manage_all = can(request.user, "tokens.manage_all")
    token_queryset = PersonalAccessToken.objects.select_related("user")
    if not can_manage_all:
        token_queryset = token_queryset.filter(user=request.user)
    token = get_object_or_404(token_queryset, pk=pk)
    require(request.user, "token.revoke", token)
    if request.method == "POST":
        revoke_token(token, request.user)
        messages.success(request, _("Token revoked."))
        return redirect(
            "token_admin_list"
            if can(request.user, "tokens.manage_all")
            else "token_list"
        )
    return render(
        request,
        "tokens/token_revoke_confirm.html",
        {"token": token, "show_owner": can_manage_all},
    )
