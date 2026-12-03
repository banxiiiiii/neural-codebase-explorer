import pytest

from app.ingestion.chunker import chunk_python
from app.ingestion.splitting import (
    MAX_CHUNK_BYTES,
    MAX_CHUNK_LINES,
    source_text,
    split_source_range,
)
from app.schemas.code_chunk import CodeChunk


def extract(code, version="v1"):
    return list(chunk_python(code, file_path="example.py", repo_id="r",
                             index_version=version, commit_sha="snapshot:test"))


@pytest.mark.parametrize("header,indent,symbol", [
    ("@register\nasync def calculate(values):\n", "    ", "calculate"),
    ("@register\nclass Catalog:\n", "    ", "Catalog"),
    ("class Catalog:\n    @staticmethod\n    async def calculate(values):\n",
     "        ", "Catalog.calculate"),
    ("if ENABLED:\n", "    ", "<module>:1"),
])
def test_long_symbols_have_bounded_exact_fragments_with_shared_identity(header, indent, symbol):
    code = header + "".join(f"{indent}value_{i} = {i}\n" for i in range(MAX_CHUNK_LINES + 3))
    items = [item for item in extract(code) if item.symbol_name == symbol]
    assert len(items) > 1
    assert {item.chunk_type for item in items} == {"subchunk"}
    assert len({item.symbol_id for item in items}) == 1
    assert len({item.chunk_id for item in items}) == len(items)
    covered = []
    for item in items:
        assert item.code == source_text(code.split("\n"), item.start_line, item.end_line)
        assert item.end_line - item.start_line + 1 <= MAX_CHUNK_LINES
        assert len(item.code.encode("utf-8")) <= MAX_CHUNK_BYTES
        assert CodeChunk.model_validate_json(item.model_dump_json()) == item
        covered.extend(range(item.start_line, item.end_line + 1))
    assert covered == list(range(items[0].start_line, len(code.splitlines()) + 1))
    assert extract(code) == extract(code)
    shifted = [item for item in extract("\n" + code, "v2") if item.symbol_name == symbol]
    assert [item.symbol_id for item in shifted] == [item.symbol_id for item in items]
    assert [item.content_hash for item in shifted] == [item.content_hash for item in items]
    assert all(a.chunk_id != b.chunk_id for a, b in zip(items, shifted, strict=True))


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_utf8_budget_preserves_unicode_and_physical_line_endings(newline):
    code = newline.join(["def café():"] + [f"    v{i} = '{'é' * 500}'" for i in range(8)])
    items = extract(code)
    assert len(items) > 1  # Byte limit, rather than the line limit, forces splitting.
    assert newline.join(item.code for item in items) == code
    assert all(len(item.code.encode("utf-8")) <= MAX_CHUNK_BYTES for item in items)


def test_oversized_physical_line_creates_a_gap_without_losing_neighboring_lines():
    code = "def prepare():\n    start = 1\n    huge = '" + "😀" * 1024 + (
        "'\n    end = 2\n    return end\n"
    )
    first, last = extract(code)
    assert [(item.start_line, item.end_line) for item in (first, last)] == [(1, 2), (4, 5)]
    assert first.symbol_id == last.symbol_id
    assert first.chunk_type == last.chunk_type == "subchunk"
    assert "huge" not in first.code + last.code
    assert first.code == "def prepare():\n    start = 1"
    assert last.code == "    end = 2\n    return end"


def test_splitter_handles_crlf_budget_edge_and_terminal_oversized_lines():
    lines = ["é\r", "é\r", "too large", "ok\r", "too large"]
    ranges = list(split_source_range(lines, 1, 5, max_lines=80, max_bytes=5))
    assert ranges == [(1, 1), (2, 2), (4, 4)]
    assert all(len(source_text(lines, a, b).encode("utf-8")) <= 5 for a, b in ranges)
    assert list(split_source_range(["too large"], 1, 1, max_bytes=1)) == []
    assert list(split_source_range(["ab", "cd"], 1, 2, max_bytes=5)) == [(1, 2)]


@pytest.mark.parametrize("kwargs", [{"max_lines": 0}, {"max_bytes": 0}])
def test_invalid_budgets_are_rejected(kwargs):
    with pytest.raises(ValueError, match="positive"):
        list(split_source_range(["pass"], 1, 1, **kwargs))
