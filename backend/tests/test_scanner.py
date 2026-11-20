from pathlib import Path

import pytest

from app.ingestion.file_scanner import (
    MAX_FILE_BYTES,
    ImportProblem,
    resolve_repository,
    scan_python,
)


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
