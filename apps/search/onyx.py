import json
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings

from apps.search.engine import (
    EngineAuthError,
    EngineConnectionError,
    EngineError,
    EngineNotConfiguredError,
    EngineTimeoutError,
    IndexDocument,
    SearchResponse,
    SearchResult,
)


class OnyxEngine:
    def _request(self, path, *, method="GET", payload=None):
        base_url = settings.ONYX_URL.rstrip("/")
        api_key = settings.ONYX_API_KEY
        if not base_url or not api_key:
            raise EngineNotConfiguredError("Onyx is not configured.")

        headers = {"Authorization": f"Bearer {api_key}"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode()
        request = Request(
            f"{base_url}/api/{path.lstrip('/')}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=settings.ONYX_TIMEOUT_SECONDS) as response:
                body = response.read()
        except HTTPError as error:
            if error.code in {401, 403}:
                raise EngineAuthError(
                    "Onyx rejected the credentials or permissions."
                ) from None
            raise EngineError(f"Onyx request failed with HTTP {error.code}.") from None
        except TimeoutError:
            raise EngineTimeoutError("Onyx request timed out.") from None
        except URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise EngineTimeoutError("Onyx request timed out.") from None
            raise EngineConnectionError("Onyx connection failed.") from None
        except OSError:
            raise EngineConnectionError("Onyx connection failed.") from None

        if not body:
            return None
        try:
            return json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise EngineError("Onyx returned an invalid response.") from None

    def search(self, query, collections, limit=10):
        response = self._request(
            "search",
            method="POST",
            payload={
                "query": query,
                "document_sets": collections,
                "skip_query_expansion": True,
            },
        )
        if not isinstance(response, dict) or not isinstance(
            response.get("results"), list
        ):
            raise EngineError("Onyx returned an invalid search response.")

        results = []
        for item in response["results"]:
            try:
                updated_at = item.get("updated_at")
                results.append(
                    SearchResult(
                        title=item["title"],
                        snippet=item["content"],
                        link=item.get("link") or "",
                        source_type=item["source_type"],
                        updated_at=(
                            datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
                            if updated_at
                            else None
                        ),
                    )
                )
            except (AttributeError, KeyError, TypeError, ValueError):
                raise EngineError("Onyx returned an invalid search result.") from None
        return SearchResponse(results=results[:limit], available=True)

    def index(self, document: IndexDocument, target: str) -> str:
        try:
            cc_pair_id = int(target)
        except (TypeError, ValueError):
            raise EngineError(
                "Onyx ingestion target must be a positive integer."
            ) from None
        if cc_pair_id < 1:
            raise EngineError("Onyx ingestion target must be a positive integer.")

        onyx_document = {
            "id": document.id,
            "semantic_identifier": document.title,
            "sections": [{"text": section} for section in document.sections],
            "metadata": document.metadata,
        }
        if document.updated_at:
            onyx_document["doc_updated_at"] = document.updated_at.isoformat()
        response = self._request(
            "onyx-api/ingestion",
            method="POST",
            payload={"document": onyx_document, "cc_pair_id": cc_pair_id},
        )
        if not isinstance(response, dict) or not response.get("document_id"):
            raise EngineError("Onyx returned an invalid ingestion response.")
        return str(response["document_id"])

    def delete(self, document_id: str) -> None:
        self._request(
            f"onyx-api/ingestion/{quote(document_id, safe='')}",
            method="DELETE",
        )

    def list_collections(self) -> list[str]:
        response = self._request("manage/document-set")
        if not isinstance(response, list):
            raise EngineError("Onyx returned an invalid document-set list.")
        try:
            return [item["name"] for item in response]
        except (KeyError, TypeError):
            raise EngineError("Onyx returned an invalid document-set list.") from None

    def check(self) -> bool:
        self._request("me")
        return True
