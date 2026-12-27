"""Native Windows capture; junction tests need no symbolic-link privilege."""

import ctypes
import os
import subprocess
from contextlib import contextmanager

import pytest

from app.ingestion.file_scanner import (
    ImportProblem,
    resolve_repository,
    scan_python_file,
    scan_python_report,
)
from app.ingestion.source_policy import MAX_FILE_BYTES, ScanLimits
from app.ingestion.windows_handles import DIRECTORY, REPARSE, WindowsHandles, safe_component
from app.ingestion.windows_scanner import scan_windows

native = pytest.mark.skipif(os.name != "nt", reason="requires native Windows APIs")


def junction(link, target):
    # Creation only. Cleanup removes this junction itself, never recursively follows it.
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True
    )


def remove_junction(link):
    if link.is_junction():
        link.rmdir()


@pytest.mark.parametrize(
    "name",
    [
        "..",
        ".",
        "",
        "a/b.py",
        "a\\b.py",
        "a.py:stream",
        "NUL.py",
        "CON",
        "com1.py",
        "LPT².txt",
        "name. ",
        "file.py.",
        "a\0.py",
    ],
)
def test_windows_component_rejects_aliases_devices_and_streams(name):
    assert not safe_component(name)


@native
def test_native_scan_preserves_unicode_crlf_and_all_shared_exclusions(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    content = "def normalize_inputs(value):\r\n    return 'café 🧪'\r\n"
    (repo / "café-🧪.py").write_bytes(content.encode())
    for name, data in {
        ".hidden.py": b"",
        "secrets.py": b"",
        "schema_pb2.py": b"",
        "other.js": b"",
        "binary.py": b"\0",
        "invalid.py": b"\xff",
        "oversized.py": b"x" * (MAX_FILE_BYTES + 1),
    }.items():
        (repo / name).write_bytes(data)
    (repo / "VENV").mkdir()
    (repo / "VENV" / "skip.py").touch()
    result = scan_python_report(tmp_path, repo)
    assert result.files == {"café-🧪.py": content}
    assert result.report.accepted_bytes == len(content.encode())
    assert result.report.complete and result.report.counts == {
        code: 1
        for code in (
            "hidden_entry",
            "sensitive_file",
            "generated_file",
            "unsupported_language",
            "binary_file",
            "non_utf8",
            "oversized_file",
            "excluded_path",
        )
    }
    with pytest.raises(ImportProblem):
        resolve_repository(tmp_path, "repo/café-🧪.py:stream")


@native
def test_junctions_are_never_followed_and_cannot_be_import_roots(tmp_path):
    workspace, outside = tmp_path / "workspace", tmp_path / "outside"
    repo = workspace / "repo"
    repo.mkdir(parents=True)
    outside.mkdir()
    (outside / "foreign.py").write_text("raise RuntimeError('must not read')\n")
    (repo / "good.py").write_text("value = 1\n", newline="")
    link, alias = repo / "escape", workspace / "alias"
    junction(link, outside)
    junction(alias, repo)
    try:
        result = scan_python_report(workspace, repo)
        assert result.files == {"good.py": "value = 1\n"}
        assert result.report.counts == {"symlink": 1}
        with pytest.raises(ImportProblem):
            resolve_repository(workspace, "alias")
        with pytest.raises(ImportProblem):
            scan_python_report(workspace, alias)
        with pytest.raises(ImportProblem):
            scan_python_file(workspace, link / "foreign.py")
    finally:
        remove_junction(link)
        remove_junction(alias)
    assert (outside / "foreign.py").is_file()


@native
def test_enumerated_directory_replaced_by_junction_is_rechecked_before_read(tmp_path):
    repo, outside = tmp_path / "repo", tmp_path / "outside"
    (repo / "nested").mkdir(parents=True)
    outside.mkdir()
    (outside / "foreign.py").write_text("must_not_read = True\n")

    class Replacing(WindowsHandles):
        def entries(self, handle):
            for name, attributes in super().entries(handle):
                if name == "nested":
                    (repo / "nested").rmdir()
                    junction(repo / "nested", outside)
                yield name, attributes

        def read(self, *args):
            raise AssertionError("Reparse target must never be read")

    try:
        result = scan_windows(tmp_path, repo, ScanLimits(), handles=Replacing())
        assert result.files == {} and result.report.counts == {"symlink": 1}
    finally:
        remove_junction(repo / "nested")


@native
def test_open_parent_handle_survives_path_replacement_without_reading_new_target(tmp_path):
    repo, outside = tmp_path / "repo", tmp_path / "outside"
    nested, moved = repo / "nested", repo / "moved"
    nested.mkdir(parents=True)
    outside.mkdir()
    (nested / "same.py").write_text("value = 'original'\n", newline="")
    (outside / "same.py").write_text("value = 'foreign'\n", newline="")

    class Renaming(WindowsHandles):
        nested_handle = None
        replaced = False

        @contextmanager
        def child(self, parent, name):
            with super().child(parent, name) as handle:
                if name == "nested":
                    self.nested_handle = handle
                yield handle

        def entries(self, handle):
            if handle == self.nested_handle and not self.replaced:
                # Validate both absolute move targets stay inside this test root.
                nested.resolve().relative_to(tmp_path.resolve())
                moved.resolve().relative_to(tmp_path.resolve())
                nested.rename(moved)
                junction(nested, outside)
                self.replaced = True
            yield from super().entries(handle)

    try:
        result = scan_windows(tmp_path, repo, ScanLimits(), handles=Renaming())
        assert result.files.get("nested/same.py") == "value = 'original'\n"
        assert all("foreign" not in text for text in result.files.values())
    finally:
        remove_junction(nested)


@native
def test_native_hidden_attribute_is_reported_and_read_permission_failure_is_bounded(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    path = repo / "hidden.py"
    path.write_text("value = 1\n", newline="")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.SetFileAttributesW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
    kernel.SetFileAttributesW.restype = ctypes.c_int
    assert kernel.SetFileAttributesW(str(path), 2)
    try:
        result = scan_python_report(tmp_path, repo)
        assert result.files == {} and result.report.counts == {"hidden_entry": 1}
        with pytest.raises(ImportProblem):
            scan_python_file(tmp_path, path)
    finally:
        assert kernel.SetFileAttributesW(str(path), 0x80)

    class Unreadable(WindowsHandles):
        def read(self, *args):
            raise PermissionError("private OS details")

    result = scan_windows(tmp_path, repo, ScanLimits(), handles=Unreadable())
    assert result.files == {} and result.report.counts == {"read_error": 1}
    assert "private OS details" not in result.report.model_dump_json()


@native
@pytest.mark.parametrize(
    "limits,code",
    [
        (ScanLimits(files=0), "source_limit"),
        (ScanLimits(source_bytes=0), "source_limit"),
        (ScanLimits(entries=0), "scan_limit"),
        (ScanLimits(depth=0), "scan_limit"),
    ],
)
def test_native_limits_fail_with_incomplete_report(tmp_path, limits, code):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "value.py").write_text("value = 1\n", newline="")
    with pytest.raises(ImportProblem) as caught:
        scan_windows(tmp_path, repo, limits)
    assert not caught.value.report.complete and caught.value.report.counts == {code: 1}


@native
def test_native_read_limit_rejects_growth_and_releases_handles(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    path = repo / "value.py"
    path.write_text("value = 1\n", newline="")

    class Growing(WindowsHandles):
        def read(self, handle, limit):
            path.write_bytes(b"x" * 21)
            return super().read(handle, limit)

    result = scan_windows(tmp_path, repo, ScanLimits(file_bytes=20), handles=Growing())
    assert result.files == {} and result.report.counts == {"oversized_file": 1}
    # A second independent handle can open and read after all scan contexts close.
    assert scan_python_report(tmp_path, repo).files == {"value.py": "x" * 21}


def test_platform_types_and_component_contract():
    assert safe_component("café-🧪.py") and safe_component("forecast.py")
    assert DIRECTORY != REPARSE
