from types import SimpleNamespace

from app.routes.documents import (
    _allowed,
    build_context,
    get_positional_chunks,
    get_positional_index,
    is_anaphoric,
    is_knowledge_query,
    parse_line_query,
)


def test_allowed_extensions():
    assert _allowed("notes.PDF")
    assert _allowed("scan.jpeg")
    assert not _allowed("script.exe")
    assert not _allowed("noextension")


def test_parse_line_query_variants():
    assert parse_line_query("what is line 4 of page 2") == (2, 4)
    assert parse_line_query("show the 3rd line on page 5") == (5, 3)
    assert parse_line_query("page 7, line 9") == (7, 9)
    assert parse_line_query("the second line in page 1") == (1, 2)
    assert parse_line_query("summarise this document") is None


def test_is_knowledge_query():
    assert is_knowledge_query("Can you recommend some resources?")
    assert is_knowledge_query("any project ideas for this")
    assert not is_knowledge_query("what does clause 3 say")


def test_get_positional_index():
    assert get_positional_index("what is the last paragraph") == -1
    assert get_positional_index("read the first section") == 0
    assert get_positional_index("explain the third point") == 2
    assert get_positional_index("what is the topic") is None


def test_is_anaphoric_uses_history():
    assert is_anaphoric("explain that", [])
    long_answer = SimpleNamespace(role="assistant", content="word " * 20)
    assert not is_anaphoric("explain that", [long_answer])
    assert not is_anaphoric("what is a mutex", [])


def test_build_context_dedupes_parents_and_builds_sources():
    chunks = ["alpha chunk", "beta chunk", "gamma chunk"]
    metas = [
        {"parent_text": "PARENT A", "page": 1, "line_start": 2, "line_end": 4},
        {"parent_text": "PARENT A"},
        {"parent_text": "PARENT B", "chunk_index": 9},
    ]
    context, sources = build_context(chunks, metas)
    assert context == "PARENT A\n\n---\n\nPARENT B"
    assert len(sources) == 3
    assert sources[0]["page"] == 1 and sources[0]["line_end"] == 4
    assert "page" not in sources[1]
    assert sources[2]["chunk_index"] == 9


def test_build_context_falls_back_to_chunks_without_parents():
    context, _ = build_context(["one", "two"], [{}, {}])
    assert context == "one\n\ntwo"


class FakeCollection:
    def __init__(self, rows):
        self.rows = rows

    def get(self, where=None):
        return {
            "metadatas": [m for m, _ in self.rows],
            "documents": [d for _, d in self.rows],
        }


def test_positional_chunks_first_and_last_are_ordered_by_page_and_line():
    rows = [({"page": p, "line_start": l}, f"p{p}l{l}") for p in (2, 1) for l in (5, 1)]
    col = FakeCollection(rows)
    docs, _ = get_positional_chunks(0, 1, col, n=2)
    assert docs == ["p1l1", "p1l5"]
    docs, _ = get_positional_chunks(-1, 1, col, n=2)
    assert docs == ["p2l1", "p2l5"]


def test_positional_chunks_returns_empty_on_error_or_no_data():
    assert get_positional_chunks(0, 1, FakeCollection([])) == ([], [])
    assert get_positional_chunks(0, 1, object()) == ([], [])
