from apps.search.engine import IndexDocument, SearchResponse, SearchResult


class FakeSearchEngine:
    def __init__(self):
        self.results: list[SearchResult] = []
        self.collections: list[str] = []
        self.documents: dict[str, IndexDocument] = {}
        self.search_calls: list[tuple[str, list[str], int]] = []

    def search(self, query: str, collections: list[str], limit: int) -> SearchResponse:
        self.search_calls.append((query, collections, limit))
        return SearchResponse(results=self.results[:limit], available=True)

    def index(self, document: IndexDocument, target: str) -> str:
        self.documents[document.id] = document
        return document.id

    def delete(self, document_id: str) -> None:
        self.documents.pop(document_id, None)

    def list_collections(self) -> list[str]:
        return self.collections.copy()

    def check(self) -> bool:
        return True
