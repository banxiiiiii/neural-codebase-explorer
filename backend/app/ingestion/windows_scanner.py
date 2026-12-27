"""Bounded Windows capture, with policy shared with the POSIX scanner."""

from contextlib import ExitStack
from pathlib import Path

from app.ingestion.diagnostics import ScanCollector
from app.ingestion.source_policy import (
    ImportProblem,
    ScanLimits,
    ScanResult,
    decode_python,
    excluded,
    file_exclusion,
)
from app.ingestion.windows_handles import DIRECTORY, HIDDEN, REPARSE, WindowsHandles, safe_component


def read_windows_file(workspace: Path, parts: tuple[str, ...], limit: int):
    api = WindowsHandles()
    with ExitStack() as stack:
        handle = stack.enter_context(api.root(workspace))
        for index, name in enumerate(parts):
            handle = stack.enter_context(api.child(handle, name))
            info = api.info(handle)
            if not info.disk or info.attributes & (REPARSE | HIDDEN):
                raise OSError("Invalid selection")
            if bool(info.attributes & DIRECTORY) != (index < len(parts) - 1):
                raise OSError("Unexpected entry type")
        if info.size > limit:
            return None, "oversized_file"
        return decode_python(api.read(handle, limit + 1), max_bytes=limit)


def scan_windows(
    workspace: Path, repository: Path, limits: ScanLimits, *, handles=None
) -> ScanResult:
    collector, files = ScanCollector(), {}
    entries = total_bytes = 0

    def fail(message, code, path="."):
        collector.add(code, path)
        raise ImportProblem(message, report=collector.report(files, complete=False))

    def walk(directory, parts):
        nonlocal entries, total_bytes
        for name, attributes in api.entries(directory):
            entries += 1
            if entries > limits.entries or len(parts) >= limits.depth:
                fail("The directory exceeds the scan limits.", "scan_limit")
            path_key = "/".join((*parts, name))
            try:
                path_key.encode("utf-8")
            except UnicodeEncodeError:
                collector.add("invalid_path", "<non-UTF-8 path>")
                continue
            if not safe_component(name):
                collector.add("invalid_path", path_key)
                continue
            if attributes & REPARSE:
                collector.add("symlink", path_key)
                continue
            if excluded(name) or attributes & HIDDEN:
                collector.add(
                    "hidden_entry"
                    if name.startswith(".") or attributes & HIDDEN
                    else "excluded_path",
                    path_key,
                )
                continue
            try:
                with api.child(directory, name) as child:
                    info = api.info(child)
                    if info.attributes & REPARSE:
                        collector.add("symlink", path_key)
                    elif info.attributes & HIDDEN:
                        collector.add("hidden_entry", path_key)
                    elif not info.disk:
                        collector.add("special_file", path_key)
                    elif info.attributes & DIRECTORY:
                        walk(child, (*parts, name))
                    else:
                        reason = file_exclusion(name)
                        if reason is None and info.size > limits.file_bytes:
                            reason = "oversized_file"
                        if reason:
                            collector.add(reason, path_key)
                            continue
                        data = api.read(child, limits.file_bytes + 1)
                        code, reason = decode_python(data, max_bytes=limits.file_bytes)
                        if code is None:
                            collector.add(reason, path_key)
                            continue
                        if (
                            len(files) >= limits.files
                            or total_bytes + len(data) > limits.source_bytes
                        ):
                            fail(
                                "The directory exceeds the Python source limits.",
                                "source_limit",
                                path_key,
                            )
                        files[path_key] = code
                        total_bytes += len(data)
            except OSError:
                collector.add("read_error", path_key)

    try:
        relative = repository.relative_to(workspace).parts
        if len(relative) > limits.depth:
            fail("The directory exceeds the scan limits.", "scan_limit")
        api = handles or WindowsHandles()
        with ExitStack() as stack:
            directory = stack.enter_context(api.root(workspace))
            for name in relative:
                directory = stack.enter_context(api.child(directory, name))
                info = api.info(directory)
                if not info.disk or not info.attributes & DIRECTORY or info.attributes & REPARSE:
                    fail("Choose an ordinary directory inside the configured workspace.", "symlink")
            walk(directory, ())
    except (OSError, ValueError) as exc:
        if isinstance(exc, ImportProblem):
            raise
        fail(
            "The repository could not be read. Use a local drive workspace and check permissions.",
            "read_error",
        )
    return ScanResult(dict(sorted(files.items())), collector.report(files, complete=True))
