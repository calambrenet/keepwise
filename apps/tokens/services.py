import hashlib
import secrets
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.tokens.models import PersonalAccessToken

EXPIRY_DAYS = (30, 90, 365)


def create_token(user, name, scope, days):
    if scope not in PersonalAccessToken.Scope.values:
        raise ValidationError(_("Select a valid token scope."))
    if days not in EXPIRY_DAYS:
        raise ValidationError(_("Select a valid token expiry."))

    raw = f"kw_{secrets.token_urlsafe(32)}"
    token = PersonalAccessToken.objects.create(
        user=user,
        name=name,
        scope=scope,
        prefix=raw[:12],
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(days=days),
    )
    return token, raw


def revoke_token(token, by):
    if token.revoked_at is None:
        token.revoked_at = timezone.now()
        token.revoked_by = by
        token.save(update_fields=["revoked_at", "revoked_by"])
    return token
