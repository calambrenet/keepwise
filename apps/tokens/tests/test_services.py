import hashlib

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token, revoke_token

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="member@example.com")


@pytest.mark.django_db
def test_create_token_returns_one_time_value_and_stores_only_hash(user):
    token, raw = create_token(user, "CI", PersonalAccessToken.Scope.READ, 90)

    assert raw.startswith("kw_")
    assert len(raw[3:]) >= 40
    assert token.prefix == raw[:12]
    assert token.token_hash == hashlib.sha256(raw.encode()).hexdigest()
    assert token.status == PersonalAccessToken.Status.ACTIVE
    assert raw not in str(token)
    assert token.expires_at > timezone.now()
    event = AuditEvent.objects.get(action="token.create")
    assert event.actor == user
    assert event.object_id == str(token.pk)
    assert event.metadata == {"changed_fields": ["expires_at", "name", "scope"]}
    assert raw not in str(event)


@pytest.mark.django_db
def test_create_token_returns_unique_random_values(user):
    first, first_raw = create_token(user, "First", PersonalAccessToken.Scope.READ, 30)
    second, second_raw = create_token(
        user, "Second", PersonalAccessToken.Scope.WRITE, 365
    )

    assert first_raw != second_raw
    assert first.token_hash != second.token_hash


@pytest.mark.django_db
def test_rolled_back_token_creation_leaves_no_success_event(user):
    with pytest.raises(RuntimeError), transaction.atomic():
        create_token(user, "Rollback", PersonalAccessToken.Scope.READ, 30)
        raise RuntimeError("roll back")

    assert not PersonalAccessToken.objects.exists()
    assert not AuditEvent.objects.filter(action="token.create").exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("scope", "days"),
    [("admin", 90), (PersonalAccessToken.Scope.READ, 60)],
)
def test_create_token_rejects_invalid_scope_or_expiry(user, scope, days):
    with pytest.raises(ValidationError):
        create_token(user, "Invalid", scope, days)


@pytest.mark.django_db
def test_token_status_prioritizes_revocation_over_expiry(user):
    token, _ = create_token(user, "Expired", PersonalAccessToken.Scope.READ, 30)
    token.expires_at = timezone.now()
    token.save(update_fields=["expires_at"])
    assert token.status == PersonalAccessToken.Status.EXPIRED

    token.revoked_at = timezone.now()
    token.save(update_fields=["revoked_at"])
    assert token.status == PersonalAccessToken.Status.REVOKED


@pytest.mark.django_db
def test_revoke_token_records_actor_and_is_idempotent(user):
    token, _ = create_token(user, "CI", PersonalAccessToken.Scope.WRITE, 90)
    first_revoked_at = revoke_token(token, user).revoked_at
    assert first_revoked_at is not None
    assert token.revoked_by == user
    assert token.status == PersonalAccessToken.Status.REVOKED
    assert AuditEvent.objects.filter(action="token.revoke").count() == 1

    revoke_token(token, None)
    token.refresh_from_db()
    assert token.revoked_at == first_revoked_at
    assert token.revoked_by == user
    assert AuditEvent.objects.filter(action="token.revoke").count() == 1
