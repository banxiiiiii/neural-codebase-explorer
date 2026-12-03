import os
import stat
from contextlib import contextmanager
from pathlib import Path

from app.ingestion.diagnostics import ScanCollector
from app.ingestion.source_policy import (
    EXCLUDED,
    GENERATED_SUFFIXES,
    MAX_DEPTH,
    MAX_ENTRIES,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_SOURCE_BYTES,
    SENSITIVE,
    ImportProblem,
    ScanLimits,
    ScanResult,
    SourceScanner,
    decode_python,
    file_exclusion,
)
from app.ingestion.source_policy import (
    excluded as _excluded,
)
from app.schemas.diagnostics import ScanCode

__all__ = [
    "EXCLUDED", "GENERATED_SUFFIXES", "MAX_DEPTH", "MAX_ENTRIES", "MAX_FILE_BYTES",
    "MAX_FILES", "MAX_SOURCE_BYTES", "SENSITIVE", "ImportProblem", "ScanResult", "SourceScanner",
    "decode_python", "file_exclusion", "resolve_repository", "scan_python", "scan_python_report",
]


def resolve_repository(workspace: Path, source: str) -> Path:
    try:
        requested = workspace / source
        relative = requested.relative_to(workspace)
        if any(part == ".." or _excluded(part) for part in relative.parts):
            raise ValueError
        resolved = requested.resolve(strict=True)
        if resolved != requested or not resolved.is_dir():
            raise ValueError
        return resolved
    except (ValueError, OSError, RuntimeError) as exc:
        raise ImportProblem("Choose a local directory inside the configured workspace.") from exc


@contextmanager
def _directory(path: Path | str, parent: int | None = None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def _read_python(directory: int, name: str) -> tuple[str | None, ScanCode | None]:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode):
            return None, "special_file"
        if info.st_size > MAX_FILE_BYTES:
            return None, "oversized_file"
        data = file.read(MAX_FILE_BYTES + 1)
    return decode_python(data, max_bytes=MAX_FILE_BYTES)


def scan_python(workspace: Path, repository: Path) -> dict[str, str]:
    return scan_python_report(workspace, repository).files


def scan_python_report(workspace: Path, repository: Path) -> ScanResult:
    if os.name == "nt":
        from app.ingestion.windows_scanner import scan_windows

        return scan_windows(workspace, repository, ScanLimits(
            MAX_FILE_BYTES, MAX_SOURCE_BYTES, MAX_FILES, MAX_ENTRIES, MAX_DEPTH,
        ))
    collector = ScanCollector()
    files: dict[str, str] = {}

    def fail(message: str, code: ScanCode, path: str = ".") -> None:
        collector.add(code, path)
        raise ImportProblem(message, report=collector.report(files, complete=False))

    if os.name != "posix":
        fail(
            "Local scanning supports Windows, Linux, and macOS only.", "unsupported_platform",
        )
    entries = total_bytes = 0

    def walk(directory: int, parts: tuple[str, ...]) -> None:
        nonlocal entries, total_bytes
        with os.scandir(directory) as items:
            for item in items:
                entries += 1
                if entries > MAX_ENTRIES or len(parts) >= MAX_DEPTH:
                    fail("The directory exceeds the scan limits.", "scan_limit")
                item_parts = (*parts, item.name)
                path_key = "/".join(item_parts)
                try:
                    path_key.encode("utf-8")
                except UnicodeEncodeError:
                    collector.add("invalid_path", "<non-UTF-8 path>")
                    continue
                if item.is_symlink():
                    collector.add("symlink", path_key)
                    continue
                if _excluded(item.name):
                    collector.add("hidden_entry" if item.name.startswith(".")
                                  else "excluded_path", path_key)
                    continue
                if item.is_dir(follow_symlinks=False):
                    try:
                        with _directory(item.name, directory) as child:
                            walk(child, item_parts)
                    except OSError:
                        collector.add("read_error", path_key)
                elif item.is_file(follow_symlinks=False):
                    reason = file_exclusion(item.name)
                    if reason:
                        collector.add(reason, path_key)
                        continue
                    try:
                        code, reason = _read_python(directory, item.name)
                    except OSError:
                        collector.add("read_error", path_key)
                        continue
                    if code is None:
                        collector.add(reason, path_key)
                        continue
                    if len(files) >= MAX_FILES or total_bytes + len(code.encode("utf-8")) > MAX_SOURCE_BYTES:
                        fail("The directory exceeds the Python source limits.", "source_limit", path_key)
                    files[path_key] = code
                    total_bytes += len(code.encode("utf-8"))
                else:
                    collector.add("special_file", path_key)

    def open_repository(directory: int, parts: tuple[str, ...]) -> None:
        if not parts:
            walk(directory, ())
            return
        with _directory(parts[0], directory) as child:
            open_repository(child, parts[1:])

    try:
        with _directory(workspace) as directory:
            open_repository(directory, repository.relative_to(workspace).parts)
    except OSError:
        fail("The repository could not be read. Check its files and permissions.", "read_error")
    return ScanResult(dict(sorted(files.items())), collector.report(files, complete=True))
