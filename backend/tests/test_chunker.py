from pathlib import Path

from app.ingestion.chunker import chunk_python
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
    summary, heading = items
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
    next_heading = chunks("\n" + source, version="v2")[1]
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
    method, first, second = chunks(source)
    assert method.symbol_name == "Outer.Inner.fête"
    assert (method.start_line, method.end_line) == (3, 7)
    assert method.code == "\r\n".join(source.split("\r\n")[2:7])
    assert first.symbol_id != second.symbol_id
    assert first.chunk_id != second.chunk_id


def test_recovers_valid_definition_and_handles_empty_source():
    assert chunks("") == []
    code = "def invalid():\n    x = ?\n\ndef valid():\n    return True"
    assert [chunk.symbol_name for chunk in chunks(code)] == ["valid"]
