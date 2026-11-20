import os
import stat
from contextlib import contextmanager
from pathlib import Path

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


class ImportProblem(ValueError):
    """An indexing or path error safe to return via the API."""


def _excluded(name: str) -> bool:
    return name.startswith(".") or name.lower() in EXCLUDED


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


def _read_python(directory: int, name: str) -> str | None:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
            return None
        data = file.read(MAX_FILE_BYTES + 1)
    if b"\0" in data or len(data) > MAX_FILE_BYTES:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def scan_python(workspace: Path, repository: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    entries = total_bytes = 0

    def walk(directory: int, parts: tuple[str, ...]) -> None:
        nonlocal entries, total_bytes
        with os.scandir(directory) as items:
            for item in items:
                entries += 1
                if entries > MAX_ENTRIES or len(parts) >= MAX_DEPTH:
                    raise ImportProblem("The directory exceeds the scan limits.")
                if _excluded(item.name):
                    continue
                item_parts = (*parts, item.name)
                if item.is_dir(follow_symlinks=False):
                    with _directory(item.name, directory) as child:
                        walk(child, item_parts)
                elif item.is_file(follow_symlinks=False):
                    path = Path(item.name)
                    if (
                        path.suffix != ".py"
                        or path.stem.lower() in SENSITIVE
                        or path.stem.lower().endswith(GENERATED_SUFFIXES)
                    ):
                        continue
                    try:
                        path_key = "/".join(item_parts)
                        path_key.encode("utf-8")
                    except UnicodeEncodeError:
                        continue
                    code = _read_python(directory, item.name)
                    if code is None:
                        continue
                    files[path_key] = code
                    total_bytes += len(code.encode("utf-8"))
                    if len(files) > MAX_FILES or total_bytes > MAX_SOURCE_BYTES:
                        raise ImportProblem("The directory exceeds the Python source limits.")

    def open_repository(directory: int, parts: tuple[str, ...]) -> None:
        if not parts:
            walk(directory, ())
            return
        with _directory(parts[0], directory) as child:
            open_repository(child, parts[1:])

    try:
        with _directory(workspace) as directory:
            open_repository(directory, repository.relative_to(workspace).parts)
    except OSError as exc:
        raise ImportProblem(
            "The repository could not be read. Check its files and permissions."
        ) from exc
    return dict(sorted(files.items()))
