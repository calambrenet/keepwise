from apps.search.engine import IndexDocument, SearchResult, get_engine
from apps.search.fake import FakeSearchEngine


def test_fake_engine_search_and_document_lifecycle():
    engine = FakeSearchEngine()
    result = SearchResult("Title", "Snippet", "https://example.test", "file")
    document = IndexDocument("doc-1", "Title", ["Text"], {})
    engine.results = [result]
    engine.collections = ["collection"]

    assert engine.search("query", ["collection"], 1).results == [result]
    assert engine.search_calls == [("query", ["collection"], 1)]
    assert engine.list_collections() == ["collection"]
    assert engine.index(document, "target") == "doc-1"
    assert engine.documents == {"doc-1": document}

    engine.delete("doc-1")
    assert engine.documents == {}
    assert engine.check()


def test_fake_engine_is_used_by_test_settings():
    assert isinstance(get_engine(), FakeSearchEngine)
