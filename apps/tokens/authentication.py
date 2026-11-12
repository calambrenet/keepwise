import hashlib
from datetime import timedelta
from functools import wraps

from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from apps.audit.context import reset_context, set_context
from apps.audit.metadata import returned_ids
from apps.audit.models import AuditEvent
from apps.audit.services import record
from apps.tokens.models import PersonalAccessToken


def authenticate_token(raw):
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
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


def authenticate_bearer(request):
    parts = request.headers.get("Authorization", "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return authenticate_token(parts[1])


def token_required(scope):
    if scope not in PersonalAccessToken.Scope.values:
        raise ValueError(f"Unknown token scope: {scope}")

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            api_context = set_context(source=AuditEvent.Source.API)
            try:
                token = authenticate_bearer(request)
                if token is None:
                    record(
                        "auth.token_failed",
                        actor=None,
                        outcome=AuditEvent.Outcome.FAILED,
                        metadata={
                            "endpoint": request.path,
                            "method": request.method,
                        },
                    )
                    return JsonResponse(
                        {"error": "Invalid or missing bearer token."},
                        status=401,
                        headers={"WWW-Authenticate": 'Bearer realm="keepwise"'},
                    )

                request.user = token.user
                request.access_token = token
                token_context = set_context(actor=token.user, token=token)
                try:
                    if scope == PersonalAccessToken.Scope.WRITE and (
                        token.scope != PersonalAccessToken.Scope.WRITE
                    ):
                        response = JsonResponse(
                            {"error": "This token does not have write scope."},
                            status=403,
                        )
                    else:
                        response = view_func(request, *args, **kwargs)
                except Exception as error:
                    status = (
                        403
                        if isinstance(error, PermissionDenied)
                        else 404
                        if isinstance(error, Http404)
                        else 500
                    )
                    outcome = (
                        AuditEvent.Outcome.DENIED
                        if status == 403
                        else AuditEvent.Outcome.FAILED
                    )
                    _record_api_request(request, status, outcome)
                    raise
                else:
                    status = response.status_code
                    outcome = (
                        AuditEvent.Outcome.SUCCESS
                        if status < 400
                        else AuditEvent.Outcome.DENIED
                        if status == 403
                        else AuditEvent.Outcome.FAILED
                    )
                    _record_api_request(request, status, outcome)
                    return response
                finally:
                    reset_context(token_context)
            finally:
                reset_context(api_context)

        return csrf_exempt(login_not_required(wrapped))

    return decorator


def _record_api_request(request, status, outcome):
    metadata = {
        "endpoint": request.path,
        "method": request.method,
        "status": status,
    }
    if hasattr(request, "audit_returned_ids"):
        metadata.update(returned_ids(*request.audit_returned_ids))
    record("api.request", actor=request.user, outcome=outcome, metadata=metadata)
