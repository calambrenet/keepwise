from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.dispatch import receiver

from apps.audit.models import AuditEvent
from apps.audit.services import record


@receiver(user_logged_in, dispatch_uid="audit.user_logged_in")
def log_login(sender, request, user, **kwargs):
    record("auth.login", actor=user)


@receiver(user_logged_out, dispatch_uid="audit.user_logged_out")
def log_logout(sender, request, user, **kwargs):
    if user is not None:
        record("auth.logout", actor=user)


@receiver(user_login_failed, dispatch_uid="audit.user_login_failed")
def log_login_failed(sender, credentials, request, **kwargs):
    attempted_email = credentials.get("email") or credentials.get("username")
    record(
        "auth.login_failed",
        outcome=AuditEvent.Outcome.FAILED,
        metadata={"email": str(attempted_email)[:254]}
        if attempted_email is not None
        else {},
    )
