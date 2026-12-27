import os
import stat
from contextlib import ExitStack, contextmanager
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
    "scan_python_file",
]


def resolve_repository(workspace: Path, source: str, *, single_file: bool = False) -> Path:
    try:
        requested = workspace / source
        relative = requested.relative_to(workspace)
        if any(part == ".." or _excluded(part) for part in relative.parts):
            raise ValueError
        if single_file and (not relative.parts or len(relative.parts) > MAX_DEPTH
                            or file_exclusion(requested.name)):
            raise ValueError
        if os.name == "nt":
            from app.ingestion.windows_handles import safe_component

            if not all(map(safe_component, relative.parts)):
                raise ValueError
        resolved = requested.resolve(strict=True)
        if resolved != requested or not (resolved.is_file() if single_file else resolved.is_dir()):
            raise ValueError
        return resolved
    except (ValueError, OSError, RuntimeError) as exc:
        if single_file:
            raise ImportProblem("Choose an allowed .py file inside the configured workspace.") from exc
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


def scan_python_file(workspace: Path, target: Path) -> ScanResult:
    """Open just the selected file through anchored handles, even after a queued wait."""
    path = resolve_repository(workspace, str(target), single_file=True)
    parts = path.relative_to(workspace).parts
    try:
        if os.name == "nt":
            from app.ingestion.windows_scanner import read_windows_file

            code, reason = read_windows_file(workspace, parts, MAX_FILE_BYTES)
        elif os.name == "posix":
            with ExitStack() as stack:
                directory = stack.enter_context(_directory(workspace))
                for part in parts[:-1]:
                    directory = stack.enter_context(_directory(part, directory))
                code, reason = _read_python(directory, path.name)
        else:
            raise OSError
    except OSError as exc:
        raise ImportProblem("Cannot read this file. Check the workspace and permissions.") from exc
    collector = ScanCollector()
    if code is None:
        collector.add(reason or "read_error", path.name)
        raise ImportProblem("Choose a UTF-8 Python file up to 128 KiB without binary data.",
                            report=collector.report({}, complete=False))
    files = {path.name: code}
    return ScanResult(files, collector.report(files, complete=True))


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
