import pytest

from app.ingestion.chunker import chunk_python
from app.ingestion.diagnostics import DiagnosticCollector, ParserReport
from app.ingestion.splitting import MAX_CHUNK_BYTES


def parse(code, collector=None, path="example.py"):
    return list(chunk_python(code, file_path=path, repo_id="r", index_version="v",
                             commit_sha="snapshot:test", diagnostics=collector))


def test_syntax_and_omitted_definitions_do_not_discard_valid_methods():
    code = (
        "class Broken:\n    def invalid(self):\n        value = ?\n"
        "    def usable(self):\n        return True\n"
        "def independent(): return 42\n"
    )
    collector = DiagnosticCollector()
    items = parse(code, collector)
    assert [item.symbol_name for item in items] == ["Broken.usable", "independent"]
    report = collector.report()
    assert report.counts["syntax_error"] >= 1
    omitted = {item.symbol_name for item in report.records if item.code == "definition_omitted"}
    assert omitted == {"Broken", "Broken.invalid"}
    assert all(item.file_path == "example.py" for item in report.records)
    assert all(1 <= item.start_line <= item.end_line <= 6 for item in report.records)
    assert items == parse(code)  # Reporting must not change chunks or embedding text.


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_missing_anonymous_token_is_reported_with_real_inclusive_source_lines(newline):
    code = "def café(x: int = 1: pass" + newline
    collector = DiagnosticCollector()
    assert parse(code, collector) == []
    report = collector.report()
    assert report.counts["missing_syntax"] == 1
    missing = next(item for item in report.records if item.code == "missing_syntax")
    assert (missing.start_line, missing.end_line) == (1, 1)
    assert report.counts["definition_omitted"] == 1


def test_module_error_ranges_explain_conservative_recovery_without_raw_source():
    code = "good = 1; broken = ?\nready = True\n"
    collector = DiagnosticCollector()
    assert parse(code, collector) == []
    report = collector.report()
    omitted = [item for item in report.records if item.code == "module_statement_omitted"]
    assert omitted
    assert any(item.end_line == 2 for item in omitted)
    assert "broken = ?" not in report.model_dump_json()
    assert "ready = True" not in report.model_dump_json()


def test_overlapping_class_and_method_omissions_count_one_physical_line():
    code = "class C:\n    def prepare(self):\n        huge = '" + "😀" * MAX_CHUNK_BYTES + (
        "'\n        return 42\n"
    )
    collector = DiagnosticCollector()
    items = parse(code, collector)
    assert items
    assert all(not (item.start_line <= 3 <= item.end_line) for item in items)
    report = collector.report()
    assert report.counts == {"line_omitted": 1}
    assert [(item.start_line, item.end_line) for item in report.records] == [(3, 3)]
    assert "😀" not in report.model_dump_json()


def test_report_caps_records_across_files_while_preserving_total_counts():
    collector = DiagnosticCollector(limit=2)
    code = "def invalid():\n    value = ?\n"
    parse(code, collector, "first.py")
    parse(code, collector, "second.py")
    report = collector.report()
    assert len(report.records) == 2
    assert report.counts["definition_omitted"] == 2
    assert report.counts["syntax_error"] == 2
    assert report.truncated
    assert ParserReport.model_validate_json(report.model_dump_json()) == report
    report.counts["syntax_error"] = 999
    assert collector.report().counts["syntax_error"] == 2


def test_clean_and_empty_files_produce_no_findings_and_zero_limit_counts_only():
    collector = DiagnosticCollector()
    parse("", collector)
    parse("# comments only\ndef usable(): return 42\n", collector)
    assert collector.report().model_dump() == {"records": (), "counts": {}, "truncated": False}
    counts_only = DiagnosticCollector(limit=0)
    parse("value = ?\n", counts_only)
    assert counts_only.report().records == ()
    assert counts_only.report().counts["syntax_error"] >= 1
    assert counts_only.report().truncated


@pytest.mark.parametrize("limit", [-1, 101])
def test_invalid_report_limits_are_rejected(limit):
    with pytest.raises(ValueError, match="between 0 and 100"):
        DiagnosticCollector(limit)


def test_symbol_hints_are_bounded_without_copying_source():
    collector = DiagnosticCollector()
    collector.add("definition_omitted", "example.py", 1, 1, "名" * 200)
    [item] = collector.report().records
    assert len(item.symbol_name) == 160
    assert item.symbol_name.endswith("…")
    assert item.message == "An invalid or unnamed definition was omitted."
