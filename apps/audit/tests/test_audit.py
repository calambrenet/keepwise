import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import override_settings
from django.urls import path
from django.views.decorators.http import require_GET

from apps.audit.metadata import changed_fields, returned_ids, status_transition, version
from apps.audit.models import AuditEvent
from apps.audit.services import record
from apps.tokens.authentication import token_required
from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token

User = get_user_model()


@pytest.mark.django_db
def test_audit_event_is_append_only():
    event = record("test.created")
    event.action = "test.changed"

    with pytest.raises(ValidationError):
        event.save()


@pytest.mark.django_db
def test_actor_email_snapshot_survives_user_deletion():
    user = User.objects.create_user(email="actor@example.com")
    event = record("test.created", actor=user)

    user.delete()
    event.refresh_from_db()

    assert event.actor is None
    assert event.actor_email == "actor@example.com"


@pytest.mark.django_db
def test_record_uses_system_source_outside_a_request():
    event = record("system.task")

    assert event.source == AuditEvent.Source.SYSTEM
    assert event.actor is None


@require_GET
def _denied_view(request):
    raise PermissionDenied


@token_required("read")
def _token_denied_view(request):
    raise PermissionDenied


urlpatterns = [
    path("audit-test-denied/", _denied_view),
    path("audit-test-token-denied/", _token_denied_view),
]


@pytest.mark.django_db
@override_settings(ROOT_URLCONF=__name__)
def test_permission_denial_is_recorded(client):
    user = User.objects.create_user(email="actor@example.com")
    client.force_login(user)

    response = client.get("/audit-test-denied/")

    assert response.status_code == 403
    event = AuditEvent.objects.get(action="access.denied")
    assert event.actor == user
    assert event.actor_email == user.email
    assert event.outcome == AuditEvent.Outcome.DENIED
    assert event.metadata == {"path": "/audit-test-denied/"}
    assert event.source == AuditEvent.Source.PANEL


@pytest.mark.django_db
def test_panel_page_views_are_not_recorded(client):
    user = User.objects.create_user(email="actor@example.com")
    client.force_login(user)
    events_before_request = AuditEvent.objects.count()

    assert client.get("/").status_code == 200
    assert AuditEvent.objects.count() == events_before_request


def test_metadata_helpers_only_include_names_and_identifiers():
    assert changed_fields("name", "role", "name") == {
        "changed_fields": ["name", "role"]
    }
    assert status_transition("proposed", "approved") == {
        "from": "proposed",
        "to": "approved",
    }
    assert version(3) == {"version": 3}
    assert returned_ids(1, "2") == {"returned_ids": ["1", "2"]}


@pytest.mark.django_db
@override_settings(ROOT_URLCONF=__name__)
def test_token_permission_denial_is_recorded_once_as_api_request(client):
    user = User.objects.create_user(email="actor@example.com")
    _, raw = create_token(user, "CI", PersonalAccessToken.Scope.READ, 90)

    response = client.get(
        "/audit-test-token-denied/", HTTP_AUTHORIZATION=f"Bearer {raw}"
    )

    assert response.status_code == 403
    assert not AuditEvent.objects.filter(action="access.denied").exists()
    event = AuditEvent.objects.get(action="api.request")
    assert event.actor == user
    assert event.outcome == AuditEvent.Outcome.DENIED
    assert event.source == AuditEvent.Source.API
