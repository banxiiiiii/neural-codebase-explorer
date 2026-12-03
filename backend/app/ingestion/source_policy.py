"""Shared capture policy and result contract; no platform-specific filesystem calls."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.schemas.diagnostics import ScanCode, ScanReport

MAX_FILE_BYTES = 128 * 1024
MAX_SOURCE_BYTES = 4 * 1024 * 1024
MAX_FILES = 500
MAX_ENTRIES = 10_000
MAX_DEPTH = 32
EXCLUDED = {
    "build",
    "dist",
    "node_modules",
    "venv",
    "env",
    "__pycache__",
    "site-packages",
    "secrets",
    "credentials",
    "secret",
    "keys",
    "vendor",
}
SENSITIVE = {"secret", "secrets", "credential", "credentials", "private_key", "config_secrets"}
GENERATED_SUFFIXES = ("_pb2", "_pb2_grpc", "_generated")


@dataclass(frozen=True)
class ScanResult:
    files: dict[str, str]
    report: ScanReport


SourceScanner = Callable[[Path, Path], dict[str, str] | ScanResult]


@dataclass(frozen=True)
class ScanLimits:
    file_bytes: int = MAX_FILE_BYTES
    source_bytes: int = MAX_SOURCE_BYTES
    files: int = MAX_FILES
    entries: int = MAX_ENTRIES
    depth: int = MAX_DEPTH


class ImportProblem(ValueError):
    """An indexing or path error safe to return via the API."""

    def __init__(self, message: str, *, report: ScanReport | None = None):
        super().__init__(message)
        self.report = report


def excluded(name: str) -> bool:
    return name.startswith(".") or name.lower() in EXCLUDED


def decode_python(
    data: bytes, *, max_bytes: int = MAX_FILE_BYTES
) -> tuple[str | None, ScanCode | None]:
    if len(data) > max_bytes:
        return None, "oversized_file"
    if b"\0" in data:
        return None, "binary_file"
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "non_utf8"


def file_exclusion(name: str) -> ScanCode | None:
    path = Path(name)
    if excluded(name):
        return "hidden_entry" if name.startswith(".") else "excluded_path"
    if path.suffix != ".py":
        return "unsupported_language"
    if path.stem.lower() in SENSITIVE:
        return "sensitive_file"
    if path.stem.lower().endswith(GENERATED_SUFFIXES):
        return "generated_file"
    return None
