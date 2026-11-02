from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from django.conf import settings
from django.utils.module_loading import import_string


@dataclass
class SearchResult:
    title: str
    snippet: str
    link: str
    source_type: str
    score: float | None = None
    document_id: str | None = None
    updated_at: datetime | None = None


@dataclass
class SearchResponse:
    results: list[SearchResult]
    available: bool


@dataclass
class IndexDocument:
    id: str
    title: str
    sections: list[str]
    metadata: dict[str, object]
    updated_at: datetime | None = None


class EngineError(Exception):
    pass


class EngineAuthError(EngineError):
    pass


class EngineNotConfiguredError(EngineError):
    pass


class EngineConnectionError(EngineError):
    pass


class EngineTimeoutError(EngineError):
    pass


class SearchEngine(Protocol):
    def search(
        self, query: str, collections: list[str], limit: int
    ) -> SearchResponse: ...

    def index(self, document: IndexDocument, target: str) -> str: ...

    def delete(self, document_id: str) -> None: ...

    def list_collections(self) -> list[str]: ...

    def check(self) -> bool: ...


def get_engine() -> SearchEngine:
    return import_string(settings.SEARCH_ENGINE)()
