import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied

from apps.projects.models import Client, Membership, Project
from apps.search import services
from apps.search.engine import EngineError, SearchResponse, SearchResult
from apps.search.fake import FakeSearchEngine

User = get_user_model()


def test_effective_collections_merge_and_deduplicate(project):
    project.client.search_collections = ["client docs", "shared"]
    project.search_collections = ["project docs", "shared"]

    assert services.effective_collections(project) == [
        "client docs",
        "shared",
        "project docs",
    ]


def test_search_project_uses_effective_collections_and_limit(
    monkeypatch, admin, project
):
    project.client.search_collections = ["client docs"]
    project.search_collections = ["project docs"]
    engine = FakeSearchEngine()
    engine.results = [
        SearchResult(title="Result", snippet="Text", link="", source_type="file")
    ]
    monkeypatch.setattr(services, "get_engine", lambda: engine)

    response = services.search_project(admin, project, "safe query", limit=3)

    assert response.available is True
    assert response.results == engine.results
    assert engine.search_calls == [("safe query", ["client docs", "project docs"], 3)]


def test_search_project_denies_outsider_without_calling_engine(monkeypatch, project):
    outsider = User.objects.create_user(email="outsider@example.com")
    project.search_collections = ["project docs"]
    engine = FakeSearchEngine()
    monkeypatch.setattr(services, "get_engine", lambda: engine)

    with pytest.raises(PermissionDenied):
        services.search_project(outsider, project, "query")

    assert engine.search_calls == []


def test_search_project_without_collections_skips_engine(monkeypatch, admin, project):
    engine = FakeSearchEngine()
    monkeypatch.setattr(services, "get_engine", lambda: engine)

    response = services.search_project(admin, project, "query")

    assert response == SearchResponse(results=[], available=True)
    assert engine.search_calls == []


def test_search_project_engine_failure_returns_unavailable_without_sensitive_log(
    monkeypatch, caplog, admin, project
):
    project.search_collections = ["project docs"]
    engine = FakeSearchEngine()

    def fail_search(query, collections, limit):
        raise EngineError("failure: api-key-secret")

    monkeypatch.setattr(engine, "search", fail_search)
    monkeypatch.setattr(services, "get_engine", lambda: engine)

    response = services.search_project(admin, project, "private query")

    assert response == SearchResponse(results=[], available=False)
    assert "private query" not in caplog.text
    assert "api-key-secret" not in caplog.text


def _member_project(user, client_slug, collections, project_collections=()):
    client = Client.objects.create(
        name=client_slug, slug=client_slug, search_collections=list(collections)
    )
    project = Project.objects.create(
        client=client,
        name=f"Project {client_slug}",
        slug=f"project-{client_slug}",
        search_collections=list(project_collections),
    )
    Membership.objects.create(user=user, project=project, role=Membership.Role.MEMBER)
    return project


def test_search_visible_projects_unions_member_collections_first_seen(
    monkeypatch, member
):
    _member_project(member, "alpha", ["a"], ["shared"])
    _member_project(member, "beta", ["b"], ["shared"])
    outsider_project = _member_project(
        User.objects.create_user(email="other@example.com"), "gamma", ["g"]
    )
    outsider_project.search_collections = ["hidden"]
    engine = FakeSearchEngine()
    engine.results = [
        SearchResult(title="Result", snippet="Text", link="", source_type="file")
    ]
    monkeypatch.setattr(services, "get_engine", lambda: engine)

    response = services.search_visible_projects(member, "query", limit=5)

    assert response.available is True
    assert response.results == engine.results
    assert engine.search_calls == [("query", ["a", "shared", "b"], 5)]


def test_search_visible_projects_excludes_inactive_client_collections(
    monkeypatch, member
):
    _member_project(member, "alpha", ["a"])
    beta = _member_project(member, "beta", ["b"])
    beta.client.is_active = False
    beta.client.save()
    engine = FakeSearchEngine()
    monkeypatch.setattr(services, "get_engine", lambda: engine)

    services.search_visible_projects(member, "query")

    assert engine.search_calls == [("query", ["a"], 10)]


def test_search_visible_projects_without_collections_skips_engine(monkeypatch, member):
    _member_project(member, "alpha", [])
    engine = FakeSearchEngine()
    monkeypatch.setattr(services, "get_engine", lambda: engine)

    response = services.search_visible_projects(member, "query")

    assert response == SearchResponse(results=[], available=True)
    assert engine.search_calls == []


def test_search_visible_projects_engine_failure_returns_unavailable(
    monkeypatch, member
):
    _member_project(member, "alpha", ["a"])

    def fail_search(query, collections, limit):
        raise EngineError("failure: api-key-secret")

    engine = FakeSearchEngine()
    monkeypatch.setattr(engine, "search", fail_search)
    monkeypatch.setattr(services, "get_engine", lambda: engine)

    response = services.search_visible_projects(member, "private query")

    assert response == SearchResponse(results=[], available=False)
