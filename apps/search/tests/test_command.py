from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.search.engine import EngineAuthError, SearchResult
from apps.search.fake import FakeSearchEngine


def test_check_search_engine_reports_collections_and_project_titles(
    monkeypatch, project
):
    project.client.search_collections = ["Client set"]
    project.client.save(update_fields=["search_collections"])
    engine = FakeSearchEngine()
    engine.collections = ["Client set"]
    engine.results = [
        SearchResult(
            title="Synthetic result",
            snippet="Not printed",
            link="",
            source_type="file",
        )
    ]
    monkeypatch.setattr(
        "apps.search.management.commands.check_search_engine.get_engine",
        lambda: engine,
    )
    output = StringIO()
    call_command(
        "check_search_engine",
        project=project.full_slug,
        query="synthetic query",
        stdout=output,
    )

    assert "Search engine is reachable." in output.getvalue()
    assert "Client set" in output.getvalue()
    assert "Synthetic result" in output.getvalue()
    assert "Not printed" not in output.getvalue()
    assert engine.search_calls == [("synthetic query", ["Client set"], 10)]


def test_check_search_engine_auth_error_exits_nonzero(monkeypatch):
    engine = FakeSearchEngine()

    def reject_credentials():
        raise EngineAuthError("Onyx rejected the credentials or permissions.")

    monkeypatch.setattr(engine, "check", reject_credentials)
    monkeypatch.setattr(
        "apps.search.management.commands.check_search_engine.get_engine",
        lambda: engine,
    )

    with pytest.raises(CommandError) as error:
        call_command("check_search_engine")

    assert error.value.returncode == 1
