"""Audit middleware: one mcp.tool_call event per tool call, never the arguments."""

import json
import logging

import pytest
from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from django.db import connections
from django.urls import reverse
from fastmcp.exceptions import McpError, ToolError

from apps.audit.models import AuditEvent
from apps.context.models import Rule
from apps.mcp import tools
from apps.mcp.middleware import GENERIC_ERROR
from apps.projects.models import Client as ProjectClient
from apps.projects.models import Membership, Project
from apps.search import services
from apps.search.fake import FakeSearchEngine
from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token

User = get_user_model()


async def _db(fn):
    """Run sync ORM off the event loop and drop the thread's connection."""

    def _call():
        try:
            return fn()
        finally:
            connections["default"].close()

    return await sync_to_async(_call, thread_sensitive=True)()


def _events():
    return list(AuditEvent.objects.filter(action="mcp.tool_call"))


@pytest.fixture
def stranger(transactional_db):
    user = User.objects.create_user(email="stranger@example.com")
    return create_token(user, "mcp", PersonalAccessToken.Scope.READ, 90)


def test_audit_page_shows_mcp_events(client, db):
    admin = User.objects.create_user(email="boss@example.com", role=User.Role.ADMIN)
    AuditEvent.objects.create(
        action="mcp.tool_call",
        source=AuditEvent.Source.MCP,
        metadata={"tool": "list_projects"},
    )
    AuditEvent.objects.create(
        action="api.request", source=AuditEvent.Source.API, metadata={}
    )
    client.force_login(admin)

    page = client.get(reverse("audit_list"), {"source": "mcp"})

    assert page.status_code == 200
    assert b"mcp.tool_call" in page.content
    assert b"api.request" not in page.content


async def test_handshake_makes_no_events_one_per_call(mcp_client, lead, acme):
    token, raw = lead

    async with mcp_client(token=raw) as client:
        await client.list_tools()
        assert await _db(_events) == []

        await client.call_tool("list_projects")
        await client.call_tool("list_projects")

    events = await _db(_events)
    assert len(events) == 2
    for event in events:
        assert event.source == AuditEvent.Source.MCP
        assert event.outcome == AuditEvent.Outcome.SUCCESS
        assert event.token_prefix == token.prefix
        assert event.metadata == {
            "tool": "list_projects",
            "returned_ids": [str(acme[1].pk)],
        }
    assert events[0].ip == "127.0.0.1"
    assert events[0].actor_id == lead[0].user_id


async def test_search_query_text_is_never_audited(mcp_client, lead, acme, monkeypatch):
    monkeypatch.setattr(services, "get_engine", lambda: FakeSearchEngine())
    _, raw = lead

    async with mcp_client(token=raw) as client:
        await client.call_tool(
            "search", {"query": "payroll secret phrase", "project": "acme/portal"}
        )

    (event,) = await _db(_events)
    assert event.metadata["tool"] == "search"
    assert event.project_id == acme[1].pk
    dumped = await _db(
        lambda: json.dumps(
            [json.dumps(vars(e), default=str) for e in AuditEvent.objects.all()]
        )
    )
    assert "payroll" not in dumped


async def test_unknown_project_denied_without_project(mcp_client, stranger, acme):
    pat, raw = stranger
    async with mcp_client(token=raw) as client:
        with pytest.raises(ToolError, match="Project not found"):
            await client.call_tool("project_context", {"identifier": "acme/portal"})

    (event,) = await _db(_events)
    assert event.outcome == AuditEvent.Outcome.DENIED
    assert event.project_id is None
    assert event.actor_id == pat.user_id


async def test_validation_error_recorded_as_failed(mcp_client, lead):
    _, raw = lead

    async with mcp_client(token=raw) as client:
        with pytest.raises(ToolError, match="limit"):
            await client.call_tool("search", {"query": "ok", "limit": 100})

    (event,) = await _db(_events)
    assert event.outcome == AuditEvent.Outcome.FAILED
    assert event.metadata["tool"] == "search"


async def test_unexpected_error_generic_logged_failed(
    mcp_client, lead, monkeypatch, caplog
):
    def boom(user, token):
        raise ValueError("internal detail leak")

    monkeypatch.setattr(tools, "list_projects", boom)
    _, raw = lead

    async with mcp_client(token=raw) as client:
        caplog.set_level(logging.ERROR, logger="apps.mcp.middleware")
        with pytest.raises(ToolError) as excinfo:
            await client.call_tool("list_projects")

    assert GENERIC_ERROR in str(excinfo.value)
    assert "internal detail leak" not in str(excinfo.value)
    assert any(r.exc_info and r.exc_info[0] is ValueError for r in caplog.records)

    (event,) = await _db(_events)
    assert event.outcome == AuditEvent.Outcome.FAILED


# --- fixtures for the HTTP tests (committed rows for worker threads) ---------


@pytest.fixture
def acme(transactional_db):
    client = ProjectClient.objects.create(name="Acme", slug="acme")
    project = Project.objects.create(client=client, name="Portal", slug="portal")
    return client, project


@pytest.fixture
def lead(acme, transactional_db):
    member = User.objects.create_user(email="member@example.com")
    Membership.objects.create(user=member, project=acme[1], role=Membership.Role.LEAD)
    return create_token(member, "mcp", PersonalAccessToken.Scope.READ, 90)


async def test_prompt_and_resource_audit_events_and_no_listing_events(
    mcp_client, lead, stranger, acme
):
    token, raw = lead
    outsider_token, outsider_raw = stranger
    await _db(
        lambda: Rule.objects.create(
            project=acme[1],
            title="CONFIDENTIAL_RULE_TITLE",
            content="CONFIDENTIAL_RULE_BODY",
            status=Rule.Status.ACTIVE,
        )
    )

    async with mcp_client(token=raw) as client:
        await client.list_prompts()
        await client.list_resources()
        await client.list_resource_templates()
        assert (
            await _db(
                lambda: list(AuditEvent.objects.filter(source=AuditEvent.Source.MCP))
            )
            == []
        )

        await client.get_prompt("work_on_project", {"project": "acme/portal"})

    async with mcp_client(token=outsider_raw) as client:
        with pytest.raises(McpError) as err:
            await client.read_resource("keepwise://projects/acme/portal/context")
        assert err.value.error.message == "Project not found"

    prompt_events = await _db(
        lambda: list(AuditEvent.objects.filter(action="mcp.prompt_get"))
    )
    resource_events = await _db(
        lambda: list(AuditEvent.objects.filter(action="mcp.resource_read"))
    )
    assert len(prompt_events) == 1
    assert prompt_events[0].source == AuditEvent.Source.MCP
    assert prompt_events[0].outcome == AuditEvent.Outcome.SUCCESS
    assert prompt_events[0].actor_id == token.user_id
    assert prompt_events[0].token_prefix == token.prefix
    assert prompt_events[0].project_id == acme[1].pk
    assert prompt_events[0].metadata == {"prompt": "work_on_project"}

    assert len(resource_events) == 1
    assert resource_events[0].source == AuditEvent.Source.MCP
    assert resource_events[0].outcome == AuditEvent.Outcome.DENIED
    assert resource_events[0].actor_id == outsider_token.user_id
    assert resource_events[0].token_prefix == outsider_token.prefix
    assert resource_events[0].project_id is None
    assert resource_events[0].metadata == {"resource": "project_context"}

    dumped = await _db(
        lambda: json.dumps(
            [
                json.dumps(vars(e), default=str)
                for e in AuditEvent.objects.filter(source=AuditEvent.Source.MCP)
            ]
        )
    )
    assert "keepwise://" not in dumped
    assert "acme/portal" not in dumped
    assert "CONFIDENTIAL_RULE" not in dumped


async def test_prompt_unexpected_error_generic_logged_failed(
    mcp_client, lead, monkeypatch, caplog
):
    def boom(user, token, identifier):
        raise RuntimeError("secret prompt failure detail")

    monkeypatch.setattr(tools, "work_on_project", boom)
    _, raw = lead

    async with mcp_client(token=raw) as client:
        caplog.set_level(logging.ERROR, logger="apps.mcp.middleware")
        with pytest.raises(McpError) as excinfo:
            await client.get_prompt("work_on_project", {"project": "acme/portal"})

    assert GENERIC_ERROR in str(excinfo.value)
    assert "secret prompt failure detail" not in str(excinfo.value)
    assert any(r.exc_info and r.exc_info[0] is RuntimeError for r in caplog.records)

    (event,) = await _db(
        lambda: list(AuditEvent.objects.filter(action="mcp.prompt_get"))
    )
    assert event.outcome == AuditEvent.Outcome.FAILED
    assert event.metadata == {"prompt": "work_on_project"}
