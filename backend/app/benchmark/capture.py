"""Benchmark-only capture of private, validated GithubImporter output.

The application's POSIX scanner remains unchanged. This adapter never accepts
arbitrary worktrees and does not certify production POSIX file-descriptor safety.
"""

import os
import stat
from pathlib import Path

from app.ingestion.diagnostics import ScanCollector
from app.ingestion.file_scanner import (
    EXCLUDED,
    MAX_DEPTH,
    MAX_ENTRIES,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_SOURCE_BYTES,
    ImportProblem,
    ScanResult,
    decode_python,
    file_exclusion,
)


def capture_archive(workspace: Path, repository: Path) -> ScanResult:
    workspace = workspace.resolve(strict=True)
    repository.relative_to(workspace)
    if (repository.resolve(strict=True) != repository or repository.name != "source"
            or not repository.parent.name.startswith(".nce-git-")):
        raise ImportProblem("Benchmark capture requires a private validated GitHub archive.")
    files, collector = {}, ScanCollector()
    entries = source_bytes = 0

    def walk(directory: Path, depth: int):
        nonlocal entries, source_bytes
        with os.scandir(directory) as children:
            for entry in children:
                entries += 1
                if entries > MAX_ENTRIES or depth >= MAX_DEPTH:
                    raise ImportProblem("Benchmark archive exceeds scan limits.")
                path = Path(entry.path)
                key = path.relative_to(repository).as_posix()
                if entry.is_symlink():
                    raise ImportProblem("Validated benchmark archive unexpectedly contains a link.")
                if entry.name.startswith(".") or entry.name.lower() in EXCLUDED:
                    collector.add("hidden_entry" if entry.name.startswith(".") else "excluded_path", key)
                    continue
                if entry.is_dir(follow_symlinks=False):
                    walk(path, depth + 1)
                    continue
                if not entry.is_file(follow_symlinks=False):
                    raise ImportProblem("Validated benchmark archive contains a nonregular entry.")
                reason = file_exclusion(entry.name)
                if reason:
                    collector.add(reason, key)
                    continue
                with path.open("rb") as source:
                    info = os.fstat(source.fileno())
                    if not stat.S_ISREG(info.st_mode) or path.resolve() != path:
                        raise ImportProblem("Benchmark archive capture changed during reading.")
                    raw = source.read(MAX_FILE_BYTES + 1)
                code, reason = decode_python(raw)
                if code is None:
                    collector.add(reason, key)
                    continue
                if len(files) >= MAX_FILES or source_bytes + len(raw) > MAX_SOURCE_BYTES:
                    raise ImportProblem("Benchmark archive exceeds accepted Python limits.")
                files[key] = code
                source_bytes += len(raw)

    walk(repository, 0)
    return ScanResult(dict(sorted(files.items())), collector.report(files, complete=True))
