import json
from datetime import UTC, datetime
from io import BytesIO
from json import dumps
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest
from django.test import override_settings

from apps.search.engine import EngineAuthError, EngineError, IndexDocument
from apps.search.onyx import OnyxEngine

FIXTURES = Path(__file__).parent / "fixtures" / "onyx"


class FakeResponse:
    def __init__(self, payload):
        self.body = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body


def fixture(name):
    return (FIXTURES / name).read_bytes()


@override_settings(
    ONYX_URL="http://onyx.test/",
    ONYX_API_KEY="secret-test-key",
    ONYX_TIMEOUT_SECONDS=7,
)
def test_search_builds_request_and_maps_fixture_response():
    with patch(
        "apps.search.onyx.urlopen",
        return_value=FakeResponse(fixture("search_response.json")),
    ) as urlopen:
        response = OnyxEngine().search("query", ["collection"], limit=1)

    request = urlopen.call_args.args[0]
    assert request.full_url == "http://onyx.test/api/search"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Bearer secret-test-key"
    assert json.loads(request.data) == {
        "query": "query",
        "document_sets": ["collection"],
        "skip_query_expansion": True,
    }
    assert urlopen.call_args.kwargs == {"timeout": 7}
    assert response.available
    assert len(response.results) == 1
    assert response.results[0].title == "Sample title"
    assert response.results[0].snippet == "Sample snippet"
    assert response.results[0].updated_at == datetime(2026, 1, 1, tzinfo=UTC)


@override_settings(ONYX_URL="http://onyx.test", ONYX_API_KEY="secret-test-key")
def test_index_builds_document_payload_and_returns_id():
    document = IndexDocument(
        id="safe-id",
        title="Safe title",
        sections=["Safe text"],
        metadata={"kind": "test"},
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    with patch(
        "apps.search.onyx.urlopen",
        return_value=FakeResponse(fixture("ingestion_response.json")),
    ) as urlopen:
        document_id = OnyxEngine().index(document, "42")

    request = urlopen.call_args.args[0]
    assert request.full_url == "http://onyx.test/api/onyx-api/ingestion"
    assert request.get_method() == "POST"
    assert json.loads(request.data) == {
        "document": {
            "id": "safe-id",
            "semantic_identifier": "Safe title",
            "sections": [{"text": "Safe text"}],
            "metadata": {"kind": "test"},
            "doc_updated_at": "2026-01-01T00:00:00+00:00",
        },
        "cc_pair_id": 42,
    }
    assert document_id == "fixture-document-id"


@override_settings(ONYX_URL="http://onyx.test", ONYX_API_KEY="secret-test-key")
def test_delete_and_collection_listing_use_verified_endpoints():
    with patch("apps.search.onyx.urlopen", return_value=FakeResponse(b"")) as urlopen:
        OnyxEngine().delete("id/with space")

    request = urlopen.call_args.args[0]
    assert (
        request.full_url == "http://onyx.test/api/onyx-api/ingestion/id%2Fwith%20space"
    )
    assert request.get_method() == "DELETE"

    with patch(
        "apps.search.onyx.urlopen",
        return_value=FakeResponse(fixture("document_sets_response.json")),
    ) as urlopen:
        assert OnyxEngine().list_collections() == ["Sample document set"]
    assert (
        urlopen.call_args.args[0].full_url == "http://onyx.test/api/manage/document-set"
    )


@override_settings(ONYX_URL="http://onyx.test", ONYX_API_KEY="secret-test-key")
def test_check_uses_authenticated_me_endpoint():
    with patch(
        "apps.search.onyx.urlopen",
        return_value=FakeResponse(dumps({"account_type": "STANDARD"}).encode()),
    ) as urlopen:
        assert OnyxEngine().check()
    assert urlopen.call_args.args[0].full_url == "http://onyx.test/api/me"


@override_settings(ONYX_URL="http://onyx.test", ONYX_API_KEY="secret-test-key")
def test_auth_error_does_not_expose_key_in_error_or_logs(caplog):
    error = HTTPError(
        "http://onyx.test/api/search",
        403,
        "Forbidden",
        None,
        BytesIO(b"secret-test-key"),
    )
    with patch("apps.search.onyx.urlopen", side_effect=error):
        with pytest.raises(EngineAuthError) as exc_info:
            OnyxEngine().search("query", [])

    assert "secret-test-key" not in str(exc_info.value)
    assert "secret-test-key" not in caplog.text


@override_settings(ONYX_URL="http://onyx.test", ONYX_API_KEY="secret-test-key")
@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (TimeoutError(), "timed out"),
        (URLError("connection failed"), "connection failed"),
    ],
)
def test_network_failures_map_to_engine_error(failure, message):
    with patch("apps.search.onyx.urlopen", side_effect=failure):
        with pytest.raises(EngineError, match=message):
            OnyxEngine().check()
