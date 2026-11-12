import json
from datetime import timedelta

import pytest
from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from django.db import connections
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.mcp.auth import KeepWiseTokenVerifier
from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}
ACCEPT = {"Accept": "application/json, text/event-stream"}


def sync(fn):
    """Run fn on the shared asgiref worker thread, then release its connection.

    Async tests cannot touch the ORM from the event loop thread, and a
    connection left open on the worker thread blocks test database teardown.
    """
    inner = sync_to_async(fn, thread_sensitive=True)

    def close():
        connections["default"].close()  # the registry is thread-local

    async def wrapped(*args, **kwargs):
        try:
            return await inner(*args, **kwargs)
        finally:
            await sync_to_async(close, thread_sensitive=True)()

    return wrapped


@pytest.fixture
def verifier_user(transactional_db):
    # transactional_db: the verifier's ORM runs on an asgiref worker thread,
    # which only sees committed rows.
    return get_user_model().objects.create_user(
        email="verifier@example.com", password="pass-123"
    )


@pytest.fixture
def read_token(verifier_user):
    return create_token(verifier_user, "MCP test", PersonalAccessToken.Scope.READ, 90)


async def _verify(raw):
    return await KeepWiseTokenVerifier().verify_token(raw)


async def test_valid_token_returns_access_token(read_token):
    token, raw = read_token

    access = await _verify(raw)

    assert access is not None
    assert access.token == raw
    assert access.client_id == token.prefix
    assert access.scopes == [PersonalAccessToken.Scope.READ]
    assert access.claims == {"token_id": token.pk}


async def test_valid_token_stamps_last_used(read_token):
    token, raw = read_token

    await _verify(raw)

    await sync(token.refresh_from_db)()
    assert token.last_used_at is not None


async def test_last_use_is_recorded_once_per_minute(read_token):
    token, raw = read_token
    await _verify(raw)
    await sync(token.refresh_from_db)()
    first_use = token.last_used_at

    await _verify(raw)

    await sync(token.refresh_from_db)()
    assert token.last_used_at == first_use


@pytest.mark.parametrize("raw", ["", "kw_not_a_real_token"])
async def test_unknown_token_is_rejected_and_audited(transactional_db, raw):
    access = await _verify(raw)

    assert access is None
    event = await sync(AuditEvent.objects.get)(action="auth.token_failed")
    assert event.source == AuditEvent.Source.MCP
    assert event.outcome == AuditEvent.Outcome.FAILED
    assert event.actor is None
    assert raw == "" or raw not in json.dumps(event.metadata)


async def test_revoked_token_is_rejected(read_token):
    token, raw = read_token
    await sync(PersonalAccessToken.objects.filter(pk=token.pk).update)(
        revoked_at=timezone.now()
    )

    assert await _verify(raw) is None


async def test_expired_token_is_rejected(read_token):
    token, raw = read_token
    await sync(PersonalAccessToken.objects.filter(pk=token.pk).update)(
        expires_at=timezone.now() - timedelta(minutes=1)
    )

    assert await _verify(raw) is None


async def test_inactive_user_token_is_rejected(read_token, verifier_user):
    _, raw = read_token
    verifier_user.is_active = False
    await sync(verifier_user.save)()

    assert await _verify(raw) is None


async def test_request_without_authorization_header_gets_401(asgi_http):
    async with asgi_http() as client:
        response = await client.post("/mcp", json=INITIALIZE, headers=ACCEPT)

    assert response.status_code == 401
    assert "Bearer" in response.headers["WWW-Authenticate"]


async def test_session_cookie_alone_is_not_authentication(asgi_http):
    async with asgi_http() as client:
        client.cookies.set("sessionid", "not-a-token")
        response = await client.post("/mcp", json=INITIALIZE, headers=ACCEPT)

    assert response.status_code == 401


async def test_token_in_query_string_is_not_authentication(asgi_http, read_token):
    _, raw = read_token

    async with asgi_http() as client:
        response = await client.post(
            f"/mcp?token={raw}", json=INITIALIZE, headers=ACCEPT
        )

    assert response.status_code == 401


async def test_valid_token_initializes_session(asgi_http, read_token):
    _, raw = read_token

    async with asgi_http() as client:
        response = await client.post(
            "/mcp",
            json=INITIALIZE,
            headers={**ACCEPT, "Authorization": f"Bearer {raw}"},
        )

    assert response.status_code == 200


async def test_revoked_token_over_http_gets_401(asgi_http, read_token):
    token, raw = read_token
    await sync(PersonalAccessToken.objects.filter(pk=token.pk).update)(
        revoked_at=timezone.now()
    )

    async with asgi_http() as client:
        response = await client.post(
            "/mcp",
            json=INITIALIZE,
            headers={**ACCEPT, "Authorization": f"Bearer {raw}"},
        )

    assert response.status_code == 401
    assert await sync(AuditEvent.objects.filter(action="auth.token_failed").exists)()


async def test_unknown_host_is_rejected(asgi_http, read_token):
    _, raw = read_token

    async with asgi_http() as client:
        response = await client.post(
            "/mcp",
            json=INITIALIZE,
            headers={
                **ACCEPT,
                "Authorization": f"Bearer {raw}",
                "Host": "evil.example",
            },
        )

    assert response.status_code == 421
