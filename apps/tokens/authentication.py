import hashlib
from datetime import timedelta
from functools import wraps

from django.contrib.auth.decorators import login_not_required
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from apps.tokens.models import PersonalAccessToken


def authenticate_bearer(request):
    parts = request.headers.get("Authorization", "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None

    token_hash = hashlib.sha256(parts[1].encode()).hexdigest()
    try:
        token = PersonalAccessToken.objects.select_related("user").get(
            token_hash=token_hash
        )
    except PersonalAccessToken.DoesNotExist:
        return None

    now = timezone.now()
    if token.status != PersonalAccessToken.Status.ACTIVE or not token.user.is_active:
        return None

    last_use_limit = now - timedelta(minutes=1)
    if token.last_used_at is None or token.last_used_at <= last_use_limit:
        updated = (
            PersonalAccessToken.objects.filter(
                pk=token.pk,
                revoked_at__isnull=True,
                expires_at__gt=now,
                user__is_active=True,
            )
            .filter(Q(last_used_at__isnull=True) | Q(last_used_at__lte=last_use_limit))
            .update(last_used_at=now)
        )
        if updated:
            token.last_used_at = now
    return token


def token_required(scope):
    if scope not in PersonalAccessToken.Scope.values:
        raise ValueError(f"Unknown token scope: {scope}")

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            token = authenticate_bearer(request)
            if token is None:
                return JsonResponse(
                    {"error": "Invalid or missing bearer token."},
                    status=401,
                    headers={"WWW-Authenticate": 'Bearer realm="keepwise"'},
                )
            if scope == PersonalAccessToken.Scope.WRITE and (
                token.scope != PersonalAccessToken.Scope.WRITE
            ):
                return JsonResponse(
                    {"error": "This token does not have write scope."},
                    status=403,
                )
            request.user = token.user
            request.access_token = token
            return view_func(request, *args, **kwargs)

        return csrf_exempt(login_not_required(wrapped))

    return decorator
