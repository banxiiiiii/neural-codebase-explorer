import json
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, perf_counter, sleep

from app.benchmark.artifacts import digest, environment, storage_bytes, write_json
from app.benchmark.capture import capture_archive
from app.benchmark.models import CorpusSpec
from app.ingestion.chunker import CHUNKING_VERSION, stable_hash
from app.ingestion.diagnostics import ScanCollector
from app.ingestion.file_scanner import ScanResult
from app.ingestion.git_manager import GitCheckout, GithubImporter
from app.ml.embedding_service import Embedder, OfflineEmbedder
from app.storage.store import SnapshotStore
from app.workers.indexing_worker import IndexingWorker


class MeasuredEmbedder:
    def __init__(self, delegate: Embedder, progress=print):
        self.delegate, self.config, self.progress = delegate, delegate.config, progress
        self.document_seconds = 0.0
        self.documents = 0

    def embed_documents(self, texts):
        start = perf_counter()
        result = self.delegate.embed_documents(texts)
        self.document_seconds += perf_counter() - start
        self.documents += len(texts)
        self.progress(f"Encoded {self.documents} documents", flush=True)
        return result

    def embed_query(self, text):
        return self.delegate.embed_query(text)


class PinnedImporter:
    def __init__(self, corpus, importer=None):
        self.repositories = {repo.source: repo for repo in corpus.repositories}
        self.importer = importer or GithubImporter()

    def prepare(self, workspace, source):
        return self.importer.prepare(workspace, source,
                                     commit_sha=self.repositories[source].commit_sha)


class CapturedReplay:
    """Internal adapter over completed captures; never reads or executes a worktree."""
    def __init__(self, workspace, corpus, snapshots):
        self.workspace, self.corpus, self.snapshots = workspace, corpus, snapshots
        self.by_url = {repo.source: repo for repo in corpus.repositories}

    @contextmanager
    def prepare(self, workspace, source):
        repo = self.by_url[source]
        snapshot = self.snapshots[repo.repo_id]
        yield GitCheckout(workspace / repo.repo_id, snapshot.commit_sha,
                          ScanCollector().report({}, complete=True))

    def scan(self, workspace, path):
        if workspace != self.workspace or path.parent != workspace:
            raise ValueError("Captured replay is outside its configured workspace")
        snapshot = self.snapshots[path.name]
        return ScanResult(dict(snapshot.files), snapshot.diagnostics.scanner)


def catalog(corpus, snapshots) -> dict:
    repositories = {}
    for spec in corpus.repositories:
        snapshot = snapshots[spec.repo_id]
        symbols = {}
        for chunk in snapshot.dense.chunks:
            item = symbols.setdefault(chunk.symbol_id, {
                "symbol_id": chunk.symbol_id, "file_path": chunk.file_path, "symbol_name": chunk.symbol_name,
                "start_line": chunk.start_line, "end_line": chunk.end_line, "chunks": [],
            })
            item["start_line"] = min(item["start_line"], chunk.start_line)
            item["end_line"] = max(item["end_line"], chunk.end_line)
            item["chunks"].append({"chunk_id": chunk.chunk_id, "start_line": chunk.start_line,
                                    "end_line": chunk.end_line, "code_sha256": stable_hash(chunk.code)})
        repositories[spec.repo_id] = {
            "source": spec.source, "commit_sha": snapshot.commit_sha,
            "runtime_repo_id": stable_hash("public_git", spec.source),
            "index_version": snapshot.version,
            "files": {path: stable_hash(code) for path, code in snapshot.files.items()},
            "symbols": list(symbols.values()), "chunks": len(snapshot.dense.chunks),
        }
    identity = {key: {field: value[field] for field in ("source", "commit_sha", "files")}
                for key, value in repositories.items()}
    return {"schema_version": 1, "chunking_version": CHUNKING_VERSION,
            "corpus_fingerprint": digest({"repositories": identity, "chunking": CHUNKING_VERSION}),
            "repositories": repositories}


def read_snapshots(directory: Path, workspace: Path, corpus: CorpusSpec):
    directory.resolve(strict=True).relative_to(workspace.resolve(strict=True))
    store = SnapshotStore(directory, workspace)
    try:
        if any(job.status.value not in {"COMPLETED", "FAILED"} for job in store.metadata.jobs()):
            raise ValueError("Benchmark index has unfinished jobs")
        records = {repo.source: repo for repo in store.metadata.repositories()}
        result = {}
        for spec in corpus.repositories:
            record = records.get(spec.source)
            if record is None or record.commit_sha != spec.commit_sha or not record.active_index_version:
                raise ValueError("Saved benchmark corpus does not match the pinned repositories")
            result[spec.repo_id] = store.load(record.repo_id, record.active_index_version)
        return result
    finally:
        store.close()


def build_index(corpus: CorpusSpec, workspace: Path, directory: Path, encoder: Embedder,
                *, prepared: Path | None = None, progress=print) -> dict:
    workspace.mkdir(parents=True, exist_ok=True)
    workspace = workspace.resolve(strict=True)
    directory = directory.resolve()
    directory.relative_to(workspace)
    if directory.exists():
        raise ValueError("Use a new benchmark index directory; existing state is never overwritten")
    directory.mkdir(parents=True)
    captured = read_snapshots(prepared, workspace, corpus) if prepared else None
    replay = CapturedReplay(workspace, corpus, captured) if captured else None
    measured = MeasuredEmbedder(encoder, progress)
    store = SnapshotStore(directory, workspace)
    worker = IndexingWorker(workspace, measured, store=store,
                            scanner=replay.scan if replay else capture_archive,
                            git_importer=replay or PinnedImporter(corpus))
    records, snapshots = {}, {}
    try:
        for spec in corpus.repositories:
            progress(f"Indexing {spec.repo_id} at {spec.commit_sha}", flush=True)
            before_seconds, before_documents = measured.document_seconds, measured.documents
            start = perf_counter()
            imported = worker.enqueue(spec.source, "public_git")
            deadline = monotonic() + 3600
            while worker.job(imported.job_id).status.value not in {"COMPLETED", "FAILED"}:
                if monotonic() > deadline:
                    raise TimeoutError("Benchmark indexing exceeded one hour")
                sleep(0.05)
            elapsed = perf_counter() - start
            job = worker.job(imported.job_id)
            if job.status.value != "COMPLETED":
                raise ValueError(f"Benchmark indexing failed for {spec.repo_id}: {job.error}")
            snapshot = worker.snapshot(imported.repo_id)
            if snapshot.commit_sha != spec.commit_sha:
                raise ValueError("Benchmark import silently changed its pinned commit")
            snapshots[spec.repo_id] = snapshot
            encoding_seconds = measured.document_seconds - before_seconds
            documents = measured.documents - before_documents
            records[spec.repo_id] = {
                "index_seconds": elapsed, "document_embedding_seconds": encoding_seconds,
                "embedded_documents": documents,
                "documents_per_second": documents / encoding_seconds if encoding_seconds else None,
                "source_bytes": sum(len(code.encode()) for code in snapshot.files.values()),
                "files": len(snapshot.files), "chunks": len(snapshot.dense.chunks),
                "symbols": len({chunk.symbol_id for chunk in snapshot.dense.chunks}),
                "diagnostics": snapshot.diagnostics.model_dump(mode="json"),
            }
        result = {"schema_version": 1, "status": "completed", "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
                  "capture_method": "completed_capture_replay" if prepared else "validated_private_archive",
                  "corpus": corpus.model_dump(), "catalog": catalog(corpus, snapshots),
                  "embedding": asdict(encoder.config), "repositories": records, "environment": environment()}
    except BaseException:
        write_json(directory / "benchmark-index.json", {"status": "failed"})
        raise
    finally:
        worker.close()
        store.close()
    result["closed_store_bytes"] = storage_bytes(directory)
    write_json(directory / "benchmark-index.json", result)
    return result


def prepare(corpus, workspace, directory, progress=print):
    return build_index(corpus, workspace, directory, OfflineEmbedder(), progress=progress)


def index_manifest(path: Path) -> dict:
    result = json.loads((path / "benchmark-index.json").read_text(encoding="utf-8"))
    if result.get("status") != "completed":
        raise ValueError("Benchmark index did not complete")
    return result
