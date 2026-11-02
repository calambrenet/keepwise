from django.core.exceptions import PermissionDenied

from apps.audit.context import reset_context, set_context
from apps.audit.models import AuditEvent
from apps.audit.services import record


class AuditContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = set_context(
            source=AuditEvent.Source.PANEL,
            actor=getattr(request, "user", None),
            token=getattr(request, "access_token", None),
            ip=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:200],
        )
        try:
            return self.get_response(request)
        finally:
            reset_context(token)

    def process_exception(self, request, exception):
        # Token requests already record the denial as api.request.
        if isinstance(exception, PermissionDenied) and not hasattr(
            request, "access_token"
        ):
            record(
                "access.denied",
                outcome=AuditEvent.Outcome.DENIED,
                metadata={"path": request.path},
            )
