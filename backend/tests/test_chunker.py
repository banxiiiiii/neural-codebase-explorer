from pathlib import Path

import pytest

from app.ingestion.chunker import MAX_MODULE_BYTES, MAX_MODULE_LINES, chunk_python, stable_hash
from app.schemas.code_chunk import CodeChunk

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "sample_python_repo"


def chunks(code: str, version: str = "v1") -> list[CodeChunk]:
    return list(
        chunk_python(
            code,
            file_path="report.py",
            repo_id="repo-a",
            index_version=version,
            commit_sha="snapshot:example",
        )
    )


def test_fixture_chunks_round_trip_and_keep_decorator_lines():
    source = (FIXTURE / "report.py").read_text()
    items = chunks(source)
    summary, report, heading = items
    assert (report.symbol_name, report.chunk_type, report.start_line, report.end_line) == (
        "Report", "class", 6, 9,
    )
    assert report.code == "\n".join(source.split("\n")[5:9])
    assert (summary.symbol_name, summary.chunk_type, summary.start_line, summary.end_line) == (
        "format_summary",
        "function",
        1,
        3,
    )
    assert (heading.symbol_name, heading.chunk_type, heading.start_line, heading.end_line) == (
        "Report.heading",
        "method",
        7,
        9,
    )
    assert heading.code == "\n".join(source.split("\n")[6:9])
    assert "Class: Report\nSymbol: Report.heading" in heading.embedding_text
    assert CodeChunk.model_validate_json(heading.model_dump_json()) == heading
    assert chunks(source) == items
    next_heading = chunks("\n" + source, version="v2")[2]
    assert next_heading.start_line == heading.start_line + 1
    assert next_heading.symbol_id == heading.symbol_id
    assert next_heading.chunk_id != heading.chunk_id
    assert next_heading.content_hash == heading.content_hash


def test_multiline_async_nested_class_and_repeated_names():
    source = (
        "class Outer:\r\n"
        "    class Inner:\r\n"
        "        @classmethod\r\n"
        "        async def fête(\r\n"
        "            cls, item\r\n"
        "        ):\r\n"
        "            return item  # original\r\n"
        "def repeat(): return 1\r\n"
        "def repeat(): return 2\r\n"
    )
    outer, inner, method, first, second = chunks(source)
    assert (outer.symbol_name, outer.chunk_type, outer.start_line, outer.end_line) == (
        "Outer", "class", 1, 7,
    )
    assert (inner.symbol_name, inner.chunk_type, inner.start_line, inner.end_line) == (
        "Outer.Inner", "class", 2, 7,
    )
    assert method.symbol_name == "Outer.Inner.fête"
    assert (method.start_line, method.end_line) == (3, 7)
    assert method.code == "\r\n".join(source.split("\r\n")[2:7])
    assert first.symbol_id != second.symbol_id
    assert first.chunk_id != second.chunk_id


def test_recovers_valid_definition_and_handles_empty_source():
    assert chunks("") == []
    code = "def invalid():\n    x = ?\n\ndef valid():\n    return True"
    assert [chunk.symbol_name for chunk in chunks(code)] == ["valid"]


def test_decorated_multiline_class_keeps_exact_unicode_crlf_source():
    source = "\r\n".join([
        "@register", "class Café(", "    Base,", "):",
        '    """Original class documentation."""', "    ready = True",
        "    @staticmethod", '    def go(): return "😀"', "",
    ])
    cls, method = chunks(source)
    assert (cls.symbol_name, cls.chunk_type, cls.start_line, cls.end_line) == (
        "Café", "class", 1, 8,
    )
    assert cls.code == source.removesuffix("\r\n")
    assert (method.symbol_name, method.chunk_type, method.start_line, method.end_line) == (
        "Café.go", "method", 7, 8,
    )
    assert CodeChunk.model_validate_json(cls.model_dump_json()) == cls


def test_empty_and_duplicate_classes_have_stable_distinct_identities():
    source = (
        "class Same:\n    def run(self): return 1\n"
        "class Same:\n    def run(self): return 2\n"
        "def Same(): return 3\n"
        "class Empty: pass"
    )
    first, run1, second, run2, function, empty = chunks(source)
    assert len({item.symbol_id for item in chunks(source)}) == 6
    assert first.symbol_id != second.symbol_id
    assert function.symbol_id == stable_hash("repo-a", "report.py", "Same", "0")
    assert run1.symbol_id == stable_hash("repo-a", "report.py", "Same.run", "0")
    assert run2.symbol_id == stable_hash("repo-a", "report.py", "Same.run", "1")
    assert (empty.chunk_type, empty.start_line, empty.end_line) == ("class", 6, 6)
    assert empty.code == "class Empty: pass"
    updated = chunks(source, version="v2")
    assert [item.symbol_id for item in updated] == [item.symbol_id for item in chunks(source)]
    assert all(a.chunk_id != b.chunk_id for a, b in zip(updated, chunks(source), strict=True))


def test_invalid_class_is_omitted_but_valid_methods_are_recovered():
    source = (
        "class Broken:\n"
        "    def invalid(self):\n        x = ?\n"
        "    def valid(self):\n        return True\n"
    )
    [method] = chunks(source)
    assert method.symbol_name == "Broken.valid"
    assert (method.start_line, method.end_line) == (4, 5)


def test_module_statements_are_contiguous_and_separate_from_definitions():
    source = "\n".join([
        '"""Forecast settings."""', "import math", "SCALE = 2", "",
        "@register", "def prepare(): return SCALE", "",
        "class Worker:", "    enabled = True", "",
        'if __name__ == "__main__":', '    raise RuntimeError("Never execute imported code")',
        "SETTINGS = prepare()",
    ])
    items = chunks(source)
    first, function, cls, last = items
    assert [(item.chunk_type, item.start_line, item.end_line) for item in items] == [
        ("module", 1, 3), ("function", 5, 6), ("class", 8, 9), ("module", 11, 13),
    ]
    assert first.symbol_name == "<module>:1"
    assert last.symbol_name == "<module>:2"
    assert first.symbol_id != last.symbol_id
    assert function.symbol_id == stable_hash("repo-a", "report.py", "prepare", "0")
    assert cls.symbol_id == stable_hash("repo-a", "report.py", "class", "Worker", "0")
    for item in items:
        assert item.code == "\n".join(source.split("\n")[item.start_line - 1:item.end_line])
        assert CodeChunk.model_validate_json(item.model_dump_json()) == item
    shifted = chunks("\n" + source, version="v2")
    assert [item.symbol_id for item in shifted] == [item.symbol_id for item in items]
    assert [item.content_hash for item in shifted] == [item.content_hash for item in items]
    assert all(a.chunk_id != b.chunk_id for a, b in zip(items, shifted, strict=True))


def test_module_semicolons_unicode_and_crlf_keep_complete_lines():
    source = 'α = 1; β = 2  # Ω\r\n\r\ndef ready(): return True\r\n\r\nprint(α)\r\n'
    first, function, last = chunks(source)
    assert (first.start_line, first.end_line, first.code) == (1, 1, 'α = 1; β = 2  # Ω')
    assert function.chunk_type == "function"
    assert (last.start_line, last.end_line, last.code) == (5, 5, "print(α)")
    source = 'α = 1\r\nβ = 2  # Ω\r\n'
    [item] = chunks(source)
    assert item.code == source.removesuffix("\r\n")


@pytest.mark.parametrize("source", [
    "\n".join(f"value_{i} = {i}" for i in range(MAX_MODULE_LINES + 3)),
    "\n".join(f"value_{i} = '{'é' * 500}'" for i in range(8)),
])
def test_module_groups_obey_line_and_utf8_byte_limits_without_losing_source(source):
    items = chunks(source)
    assert len(items) > 1
    recovered = []
    for item in items:
        assert item.chunk_type == "module"
        assert item.end_line - item.start_line + 1 <= MAX_MODULE_LINES
        assert len(item.code.encode("utf-8")) <= MAX_MODULE_BYTES
        recovered.extend(item.code.split("\n"))
    assert recovered == source.split("\n")


def test_oversized_single_module_line_is_omitted_without_truncating_following_code():
    large = "DATA = '" + "😀" * (MAX_MODULE_BYTES // 4) + "'"
    [item] = chunks(large + "\nready = True\n")
    assert item.chunk_type == "module"
    assert item.code == "ready = True"
    assert item.start_line == item.end_line == len(large.split("\n")) + 1


def test_oversized_multiline_module_statement_is_split_and_following_code_retained():
    large = "DATA = [\n" + "    0,\n" * MAX_MODULE_LINES + "]"
    first, second, tail = chunks(large + "\nready = True\n")
    assert first.chunk_type == second.chunk_type == "subchunk"
    assert first.symbol_id == second.symbol_id
    assert first.chunk_id != second.chunk_id
    assert "\n".join([first.code, second.code]) == large
    assert tail.code == "ready = True"
    assert tail.symbol_id != first.symbol_id


def test_invalid_or_comment_only_module_code_is_not_indexed():
    assert chunks("# comments only\n\n") == []
    assert chunks("good = 1; broken = ?\n") == []
    function, valid = chunks("broken = ?\ndef valid(): return True\nready = True\n")
    assert function.symbol_name == "valid"
    assert (valid.start_line, valid.end_line, valid.code) == (3, 3, "ready = True")
