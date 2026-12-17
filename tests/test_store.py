"""Unit tests for Gemini File Search Store delta and chunk estimation helpers."""
from types import SimpleNamespace as NS

import store
from scraper import Article


def art(i, h):
    return Article(id=i, title=f"t{i}", url="", slug=f"t{i}-{i}", markdown="x", hash=h)


def doc(name, aid, h, state="STATE_ACTIVE"):
    meta = [NS(key="article_id", string_value=str(aid)), NS(key="hash", string_value=h)]
    return NS(
        name=name,
        display_name=f"t-{aid}.md",
        custom_metadata=meta,
        state=NS(value=state),
        size_bytes=10,
    )


class FakeClient:
    def __init__(self, docs):
        self.deleted = []
        docs_api = NS(
            list=lambda parent: iter(docs),
            delete=lambda name, config: self.deleted.append(name),
        )
        self.file_search_stores = NS(documents=docs_api)


def test_estimate_chunks():
    assert store.estimate_chunks("a " * 400) == 1
    assert store.estimate_chunks("a " * 401) == 2
    assert store.estimate_chunks("a " * 750) == 2
    assert store.estimate_chunks("a " * 751) == 3


def test_classify_delta():
    indexed = {"1": {"doc_name": "d1", "hash": "a"}, "2": {"doc_name": "d2", "hash": "old"}}
    add, upd, skip = store.classify_delta([art(1, "a"), art(2, "new"), art(3, "c")], indexed)
    assert [a.id for a in add] == [3]
    assert [(a.id, d) for a, d in upd] == [(2, "d2")]
    assert [a.id for a in skip] == [1]


def test_list_indexed_docs_dedupes_and_drops_failed():
    c = FakeClient([doc("d1", 1, "a"), doc("d1b", 1, "a"), doc("d2", 2, "b", "STATE_FAILED")])
    idx = store.list_indexed_docs(c, "stores/x")
    assert idx == {"1": {"doc_name": "d1", "hash": "a"}}
    assert c.deleted == ["d1b", "d2"]
