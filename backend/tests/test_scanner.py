import os
from pathlib import Path

import pytest

from app.ingestion.diagnostics import ScanCollector
from app.ingestion.file_scanner import (
    MAX_FILE_BYTES,
    ImportProblem,
    decode_python,
    file_exclusion,
    resolve_repository,
    scan_python,
    scan_python_report,
)


@pytest.mark.skipif(os.name != "posix", reason="production scanner requires POSIX APIs")
def test_scanner_filters_files_and_rejects_workspace_escapes(tmp_path: Path):
    workspace = tmp_path / "workspace"
    repo = workspace / "repo"
    repo.mkdir(parents=True)
    (repo / "visible.py").write_text("def usable(): pass\n")
    (repo / ".git").mkdir()
    (repo / ".git" / "hooks.py").write_text("def ignored(): pass\n")
    (repo / "venv").mkdir()
    (repo / "venv" / "setup.py").write_text("def ignored(): pass\n")
    (repo / "credentials.py").touch()
    (repo / "schema_pb2.py").touch()
    (repo / "binary.py").write_bytes(b"\x00")
    (repo / "unsupported.py").write_bytes(b"\xff")
    (repo / "oversized.py").write_bytes(b"x" * (MAX_FILE_BYTES + 1))
    (repo / "other.js").touch()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "do_not_read.py").touch()
    (repo / "escape.py").symlink_to(outside / "do_not_read.py")
    (repo / "escape").symlink_to(outside, target_is_directory=True)
    (workspace / "alias").symlink_to(repo, target_is_directory=True)

    for path in ("../outside", str(outside), "repo/escape", "alias", "repo/.git"):
        with pytest.raises(ImportProblem):
            resolve_repository(workspace, path)
    assert resolve_repository(workspace, str(repo)) == repo
    assert scan_python(workspace, resolve_repository(workspace, "repo")) == {
        "visible.py": "def usable(): pass\n",
    }


def test_scanner_explains_unsupported_platform(tmp_path: Path, monkeypatch):
    from app.ingestion import file_scanner

    # Patch only dispatch; changing os.name would change pathlib's concrete types.
    monkeypatch.setattr(file_scanner, "os", type("Unsupported", (), {"name": "unsupported"})())
    with pytest.raises(ImportProblem, match="supports Windows, Linux, and macOS") as caught:
        scan_python(tmp_path, tmp_path)
    assert caught.value.report.counts == {"unsupported_platform": 1}
    assert not caught.value.report.complete


@pytest.mark.parametrize("name,reason", [
    (".hidden.py", "hidden_entry"), ("VENV", "excluded_path"),
    ("other.js", "unsupported_language"), ("config_secrets.py", "sensitive_file"),
    ("schema_pb2.py", "generated_file"), ("model_generated.py", "generated_file"),
    ("ordinary.py", None),
])
def test_file_exclusion_classification(name, reason):
    assert file_exclusion(name) == reason


@pytest.mark.parametrize("data,reason", [
    (b"x" * (MAX_FILE_BYTES + 1), "oversized_file"),
    (b"binary\0content", "binary_file"), (b"\xff", "non_utf8"),
])
def test_source_decode_classification(data, reason):
    assert decode_python(data) == (None, reason)


def test_valid_utf8_and_crlf_remain_exact_and_empty_source_is_accepted():
    code = "name = 'café'\r\n"
    assert decode_python(code.encode("utf-8")) == (code, None)
    assert decode_python(b"") == ("", None)
    assert decode_python(b"x" * MAX_FILE_BYTES)[1] is None


def test_scan_report_caps_records_but_keeps_counts_and_utf8_totals():
    collector = ScanCollector()
    for number in range(105):
        collector.add("unsupported_language", f"file-{number}.txt")
    report = collector.report({"a.py": "é\r\n", "empty.py": ""}, complete=True)
    assert len(report.records) == 100 and report.truncated
    assert report.counts == {"unsupported_language": 105}
    assert report.accepted_files == 2 and report.accepted_bytes == 4
    assert report.complete
    report.counts["unsupported_language"] = 0
    assert collector.report({}, complete=False).counts["unsupported_language"] == 105


@pytest.mark.skipif(os.name != "posix", reason="production scanner requires POSIX APIs")
def test_production_report_classifies_skips_without_following_symlinks(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    contents = {
        "good.py": b"value = 1\r\n", ".hidden.py": b"", "config_secrets.py": b"",
        "schema_pb2.py": b"", "other.js": b"", "binary.py": b"\0",
        "non_utf8.py": b"\xff", "oversized.py": b"x" * (MAX_FILE_BYTES + 1),
    }
    for name, data in contents.items():
        (repo / name).write_bytes(data)
    (repo / "venv").mkdir()
    (repo / "venv" / "nested.py").touch()  # Count skipped directory once, not descendants.
    (repo / "link.py").symlink_to(tmp_path / "missing.py")
    os.mkfifo(repo / "pipe.py")
    result = scan_python_report(tmp_path, repo)
    assert result.files == {"good.py": "value = 1\r\n"}
    assert result.report.complete and result.report.accepted_files == 1
    assert result.report.counts == {code: 1 for code in (
        "hidden_entry", "sensitive_file", "generated_file", "unsupported_language",
        "binary_file", "non_utf8", "oversized_file", "excluded_path", "symlink", "special_file",
    )}
    assert "nested.py" not in result.report.model_dump_json()


@pytest.mark.skipif(os.name not in {"posix", "nt"}, reason="production scanner requires a supported OS")
@pytest.mark.parametrize("limit,code", [("MAX_FILES", "source_limit"), ("MAX_ENTRIES", "scan_limit")])
def test_production_scan_limits_keep_incomplete_report(tmp_path, monkeypatch, limit, code):
    from app.ingestion import file_scanner

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "one.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(file_scanner, limit, 0)
    with pytest.raises(ImportProblem) as caught:
        scan_python_report(tmp_path, repo)
    report = caught.value.report
    assert not report.complete and report.accepted_files == 0
    assert report.counts == {code: 1}
