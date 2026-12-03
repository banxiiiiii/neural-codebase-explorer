import hashlib
import json
import platform
import sys
from collections.abc import Iterable
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from app.benchmark.models import CorpusSpec, QueryRecord


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def load_corpus(path: Path) -> CorpusSpec:
    return CorpusSpec.model_validate_json(path.read_text(encoding="utf-8"))


def load_queries(path: Path) -> list[QueryRecord]:
    queries = [QueryRecord.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not queries or len({q.query_id for q in queries}) != len(queries):
        raise ValueError("Dataset must be nonempty with unique query IDs")
    if len({(q.repo_id, q.query.casefold()) for q in queries}) != len(queries):
        raise ValueError("Duplicate query text within one repository")
    return queries


def query_fingerprint(queries: Iterable[QueryRecord]) -> str:
    # Review corrections can rescore saved predictions; query/split/corpus changes cannot.
    return digest([{key: getattr(q, key) for key in ("query_id", "repo_id", "query", "category", "split")}
                   for q in sorted(queries, key=lambda query: query.query_id)])


def storage_bytes(path: Path) -> int:
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file())


def environment() -> dict:
    packages = {}
    for name in ("qdrant-client", "tree-sitter", "tree-sitter-python", "torch", "transformers",
                 "sentence-transformers", "numpy", "psutil"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    result = {"os": platform.platform(), "python": platform.python_version(),
              "cpu": platform.processor(), "packages": packages}
    root = Path(__file__).resolve().parents[1]
    result["implementation_sha256"] = {file.relative_to(root).as_posix(): file_digest(file)
                                       for file in sorted(root.rglob("*.py"))}
    if "torch" in sys.modules:
        result["torch_threads"] = sys.modules["torch"].get_num_threads()
    try:
        import psutil
        result.update(logical_cpus=psutil.cpu_count(), physical_cpus=psutil.cpu_count(logical=False),
                      system_ram_bytes=psutil.virtual_memory().total)
    except ImportError:
        pass
    return result
