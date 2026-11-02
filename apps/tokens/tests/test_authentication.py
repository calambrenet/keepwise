import json
from datetime import datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.tokens.authentication import authenticate_bearer, token_required
from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token, revoke_token

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="member@example.com")


def request_with_authorization(value):
    return RequestFactory().get("/api/v1/me", HTTP_AUTHORIZATION=value)


@token_required("read")
def read_endpoint(request):
    return JsonResponse(
        {"email": request.user.email, "token": request.access_token.name}
    )


@token_required("write")
def write_endpoint(request):
    return JsonResponse({"email": request.user.email})


@token_required("read")
def ids_endpoint(request):
    request.audit_returned_ids = [11, 12]
    return JsonResponse({"ids": request.audit_returned_ids})


@pytest.mark.django_db
@pytest.mark.parametrize(
    "header",
    [None, "Basic abc", "Bearer", "Bearer a b", "bearer ", ""],
)
def test_bearer_auth_rejects_missing_or_malformed_headers(header):
    request = RequestFactory().get("/api/v1/me")
    if header is not None:
        request = request_with_authorization(header)
    assert authenticate_bearer(request) is None


@pytest.mark.django_db
def test_token_required_returns_bearer_401_and_marks_public_csrf_exempt():
    response = read_endpoint(RequestFactory().get("/api/v1/me"))

    assert response.status_code == 401
    assert response["WWW-Authenticate"] == 'Bearer realm="keepwise"'
    assert response["Content-Type"] == "application/json"
    assert read_endpoint.login_required is False
    assert read_endpoint.csrf_exempt


@pytest.mark.django_db
def test_token_required_sets_user_and_token_on_authenticated_request(user):
    token, raw = create_token(user, "CI", PersonalAccessToken.Scope.READ, 90)

    response = read_endpoint(request_with_authorization(f"Bearer {raw}"))

    assert response.status_code == 200
    assert json.loads(response.content) == {"email": user.email, "token": token.name}


@pytest.mark.django_db
def test_token_required_rejects_read_token_for_write_scope(user):
    token, raw = create_token(user, "Read only", PersonalAccessToken.Scope.READ, 90)

    response = write_endpoint(request_with_authorization(f"Bearer {raw}"))

    assert response.status_code == 403
    assert json.loads(response.content) == {
        "error": "This token does not have write scope."
    }
    event = AuditEvent.objects.get(action="api.request")
    assert event.outcome == AuditEvent.Outcome.DENIED
    assert event.token == token
    assert event.metadata["status"] == 403


@pytest.mark.django_db
def test_token_required_allows_write_token_for_write_scope(user):
    _, raw = create_token(user, "Writer", PersonalAccessToken.Scope.WRITE, 90)

    response = write_endpoint(request_with_authorization(f"Bearer {raw}"))

    assert response.status_code == 200
    assert json.loads(response.content) == {"email": user.email}


@pytest.mark.django_db
def test_bearer_auth_is_case_insensitive_and_updates_last_used(user):
    token, raw = create_token(user, "CI", PersonalAccessToken.Scope.READ, 90)

    authenticated = authenticate_bearer(request_with_authorization(f"bEaReR {raw}"))

    assert authenticated == token
    assert authenticated.user == user
    assert authenticated.last_used_at is not None
    token.refresh_from_db()
    assert token.last_used_at == authenticated.last_used_at


@pytest.mark.django_db
def test_bearer_auth_ignores_query_parameters_and_cookies(user):
    token, raw = create_token(user, "CI", PersonalAccessToken.Scope.READ, 90)
    request = RequestFactory().get(
        f"/api/v1/me?access_token={raw}", HTTP_COOKIE=f"access_token={raw}"
    )

    assert authenticate_bearer(request) is None
    token.refresh_from_db()
    assert token.last_used_at is None


@pytest.mark.django_db
def test_bearer_auth_rejects_unknown_revoked_expired_and_inactive_tokens(user):
    assert authenticate_bearer(request_with_authorization("Bearer unknown")) is None

    revoked, revoked_raw = create_token(
        user, "Revoked", PersonalAccessToken.Scope.READ, 90
    )
    revoke_token(revoked, user)
    assert (
        authenticate_bearer(request_with_authorization(f"Bearer {revoked_raw}")) is None
    )

    expired, expired_raw = create_token(
        user, "Expired", PersonalAccessToken.Scope.READ, 30
    )
    expired.expires_at = timezone.now() - timedelta(seconds=1)
    expired.save(update_fields=["expires_at"])
    assert (
        authenticate_bearer(request_with_authorization(f"Bearer {expired_raw}")) is None
    )

    inactive, inactive_raw = create_token(
        user, "Inactive", PersonalAccessToken.Scope.READ, 90
    )
    user.is_active = False
    user.save(update_fields=["is_active"])
    assert (
        authenticate_bearer(request_with_authorization(f"Bearer {inactive_raw}"))
        is None
    )
    inactive.refresh_from_db()
    assert inactive.last_used_at is None


@pytest.mark.django_db
def test_last_used_at_updates_at_most_once_per_minute(user, monkeypatch):
    token, raw = create_token(user, "CI", PersonalAccessToken.Scope.READ, 90)
    start = timezone.now()
    monkeypatch.setattr("apps.tokens.authentication.timezone.now", lambda: start)

    authenticate_bearer(request_with_authorization(f"Bearer {raw}"))
    token.refresh_from_db()
    assert token.last_used_at == start

    monkeypatch.setattr(
        "apps.tokens.authentication.timezone.now",
        lambda: start + timedelta(seconds=59),
    )
    authenticate_bearer(request_with_authorization(f"Bearer {raw}"))
    token.refresh_from_db()
    assert token.last_used_at == start

    monkeypatch.setattr(
        "apps.tokens.authentication.timezone.now",
        lambda: start + timedelta(seconds=61),
    )
    authenticate_bearer(request_with_authorization(f"Bearer {raw}"))
    token.refresh_from_db()
    assert token.last_used_at == start + timedelta(seconds=61)


@pytest.mark.django_db
def test_me_returns_user_and_token_metadata(client, user):
    token, raw = create_token(user, "CLI", PersonalAccessToken.Scope.READ, 90)

    response = client.get(reverse("token_me"), HTTP_AUTHORIZATION=f"Bearer {raw}")

    assert response.status_code == 200
    data = response.json()
    assert data == {
        "email": user.email,
        "role": user.role,
        "token": {
            "name": token.name,
            "scope": token.scope,
            "expires_at": data["token"]["expires_at"],
        },
    }
    expires_at = datetime.fromisoformat(
        data["token"]["expires_at"].replace("Z", "+00:00")
    )
    assert abs((expires_at - token.expires_at).total_seconds()) < 0.001
    event = AuditEvent.objects.get(action="api.request")
    assert event.source == AuditEvent.Source.API
    assert event.actor == user
    assert event.token == token
    assert event.token_prefix == token.prefix
    assert event.metadata == {
        "endpoint": reverse("token_me"),
        "method": "GET",
        "status": 200,
    }


@pytest.mark.django_db
def test_token_request_records_returned_ids(user):
    _, raw = create_token(user, "CLI", PersonalAccessToken.Scope.READ, 90)

    response = ids_endpoint(request_with_authorization(f"Bearer {raw}"))

    assert response.status_code == 200
    event = AuditEvent.objects.get(action="api.request")
    assert event.metadata["returned_ids"] == ["11", "12"]


@pytest.mark.django_db
def test_invalid_token_is_audited_without_credential(client):
    raw = "kw_never-log-this-token"

    response = client.get(reverse("token_me"), HTTP_AUTHORIZATION=f"Bearer {raw}")

    assert response.status_code == 401
    event = AuditEvent.objects.get(action="auth.token_failed")
    assert event.source == AuditEvent.Source.API
    assert event.outcome == AuditEvent.Outcome.FAILED
    assert event.actor is None
    assert event.token is None
    assert event.metadata == {
        "endpoint": reverse("token_me"),
        "method": "GET",
    }
    assert raw not in str(event)


@pytest.mark.django_db
def test_me_rejects_missing_or_session_only_authentication(client, user):
    response = client.get(reverse("token_me"))
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == 'Bearer realm="keepwise"'

    client.force_login(user)
    response = client.get(reverse("token_me"))
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == 'Bearer realm="keepwise"'


@pytest.mark.django_db
@pytest.mark.parametrize(
    "credential",
    ["malformed", "unknown", "revoked", "expired", "inactive"],
)
def test_me_returns_bearer_401_for_invalid_credentials(client, user, credential):
    headers = {}
    if credential == "malformed":
        headers["HTTP_AUTHORIZATION"] = "Basic invalid"
    elif credential == "unknown":
        headers["HTTP_AUTHORIZATION"] = "Bearer kw_unknown"
    else:
        token, raw = create_token(user, credential, PersonalAccessToken.Scope.READ, 90)
        headers["HTTP_AUTHORIZATION"] = f"Bearer {raw}"
        if credential == "revoked":
            revoke_token(token, user)
        elif credential == "expired":
            token.expires_at = timezone.now() - timedelta(seconds=1)
            token.save(update_fields=["expires_at"])
        else:
            user.is_active = False
            user.save(update_fields=["is_active"])

    response = client.get(reverse("token_me"), **headers)

    assert response.status_code == 401
    assert response["WWW-Authenticate"] == 'Bearer realm="keepwise"'


@pytest.mark.django_db
def test_me_does_not_accept_token_in_query_string(client, user):
    _, raw = create_token(user, "CLI", PersonalAccessToken.Scope.READ, 90)

    response = client.get(reverse("token_me"), {"access_token": raw})

    assert response.status_code == 401
    assert response["WWW-Authenticate"] == 'Bearer realm="keepwise"'
