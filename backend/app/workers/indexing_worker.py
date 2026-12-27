import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from threading import Lock
from types import MappingProxyType
from uuid import uuid4

from app.ingestion.chunker import CHUNKING_VERSION, chunk_python, stable_hash
from app.ingestion.diagnostics import DiagnosticCollector, merge_scan_reports
from app.ingestion.file_scanner import (
    ImportProblem,
    ScanResult,
    SourceScanner,
    resolve_repository,
    scan_python_file,
    scan_python_report,
)
from app.ingestion.git_manager import GithubImporter, GitImporter
from app.ingestion.github_url import github_url
from app.ml.embedding_service import Embedder, EmbeddingConfig
from app.retrieval.dense import DenseIndex
from app.schemas.code_chunk import CodeChunk
from app.schemas.diagnostics import DiagnosticsResponse, IndexDiagnostics, ScanReport
from app.schemas.repository import ImportResponse, IndexJob, JobStatus, Repository
from app.storage.models import Snapshot
from app.storage.store import SnapshotStore

LOGGER = logging.getLogger(__name__)
MAX_REPOSITORIES = 8
MAX_JOB_HISTORY = 32
MAX_CHUNKS = 2000


class IndexBusy(ValueError):
    pass


class IndexingWorker:
    def __init__(
        self, workspace: Path, embedder: Embedder, *, store: SnapshotStore,
        scanner: SourceScanner = scan_python_report,
        git_importer: GitImporter | None = None,
    ) -> None:
        self.workspace = workspace.resolve()
        self.embedder = embedder
        self._scanner = scanner
        self._git_importer = git_importer or GithubImporter()
        self._store = store
        self._state_lock = Lock()
        self._embedding_lock = Lock()
        self._store.recover()
        self._repos = {repo.repo_id: repo for repo in store.metadata.repositories()}
        self._jobs = {job.job_id: job for job in store.metadata.jobs()}
        self._active = {
            repo.repo_id: store.load(repo.repo_id, repo.active_index_version)
            for repo in self._repos.values() if repo.active_index_version is not None
        }
        self._pending: dict[str, str] = {}
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="nce-indexer")

    def close(self) -> None:
        self._executor.shutdown()

    def repositories(self) -> list[Repository]:
        with self._state_lock:
            return list(self._repos.values())

    def job(self, job_id: str) -> IndexJob | None:
        with self._state_lock:
            return self._jobs.get(job_id)

    def snapshot(self, repo_id: str) -> Snapshot | None:
        with self._state_lock:
            if repo_id not in self._repos:
                raise KeyError(repo_id)
            return self._active.get(repo_id)

    def embed_query(self, query: str) -> list[float]:
        with self._embedding_lock:
            return self.embedder.embed_query(query)

    def job_diagnostics(self, job_id: str) -> DiagnosticsResponse | None:
        with self._state_lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            saved = self._store.metadata.job_diagnostics(job_id)
            return DiagnosticsResponse(
                scope="job", repo_id=job.repo_id, job_id=job_id, job_status=job.status,
                index_version=saved[0] if saved else None, report=saved[1] if saved else None,
            )

    def enqueue(self, source: str, source_type: str = "local") -> ImportResponse:
        if source_type == "public_git":
            captured_source = github_url(source)
            identity = ("public_git", captured_source)
            display_name = captured_source.rsplit("/", 1)[-1]
            target = captured_source
        else:
            single_file = source_type == "local_file"
            target = resolve_repository(self.workspace, source, single_file=single_file)
            captured_source = target.relative_to(self.workspace).as_posix()
            identity = (str(self.workspace), captured_source)
            if single_file:
                identity = ("local_file", *identity)
            display_name = target.name
        repo_id = stable_hash(*identity)
        with self._state_lock:
            if repo_id in self._pending:
                return ImportResponse(repo_id=repo_id, job_id=self._pending[repo_id])
            if repo_id not in self._repos:
                if len(self._repos) >= MAX_REPOSITORIES:
                    raise IndexBusy("The repository limit for this data directory has been reached.")
                repository = Repository(
                    repo_id=repo_id,
                    source_type=source_type,
                    display_name=display_name,
                    source=captured_source,
                )
            else:
                repository = self._repos[repo_id]
            job_id = uuid4().hex
            job = IndexJob(
                job_id=job_id,
                repo_id=repo_id,
                status=JobStatus.QUEUED,
                progress=0,
            )
            self._store.metadata.enqueue(repository, job, MAX_JOB_HISTORY)
            self._repos[repo_id] = repository
            self._jobs = {item.job_id: item for item in self._store.metadata.jobs()}
            self._pending[repo_id] = job_id
            self._executor.submit(self._index, target, repo_id, job_id, source_type)
        return ImportResponse(repo_id=repo_id, job_id=job_id)

    def _update(self, job_id: str, status: JobStatus, progress: float) -> None:
        with self._state_lock:
            job = self._jobs[job_id].model_copy(
                update={"status": status, "progress": progress},
            )
            self._store.metadata.save_job(job)
            self._jobs[job_id] = job

    def _capture(self, source: Path | str, source_type: str, job_id: str):
        if source_type in {"local", "local_file"}:
            self._update(job_id, JobStatus.SCANNING, 0.1)
            scanner = scan_python_file if source_type == "local_file" else self._scanner
            return scanner(self.workspace, source), None
        self._update(job_id, JobStatus.CLONING, 0.05)
        with self._git_importer.prepare(self.workspace, str(source)) as checkout:
            self._update(job_id, JobStatus.SCANNING, 0.2)
            try:
                scanned = self._scanner(self.workspace, checkout.path)
            except ImportProblem as exc:
                if exc.report is not None:
                    exc.report = merge_scan_reports(exc.report, checkout.omissions)
                raise
            if isinstance(scanned, ScanResult):
                scanned = ScanResult(scanned.files, merge_scan_reports(scanned.report, checkout.omissions))
            return scanned, checkout.commit_sha

    def _index(self, source: Path | str, repo_id: str, job_id: str, source_type: str = "local") -> None:
        version = None
        attempt = IndexDiagnostics()
        try:
            scanned, git_commit = self._capture(source, source_type, job_id)
            if isinstance(scanned, ScanResult):
                attempt = IndexDiagnostics(scanner=scanned.report)
                files = dict(sorted(scanned.files.items()))
            else:
                files = dict(sorted(scanned.items()))
            self._store.metadata.save_job_diagnostics(job_id, None, attempt)
            self._update(job_id, JobStatus.PARSING, 0.3)
            manifest = json.dumps({key: stable_hash(code) for key, code in files.items()})
            commit_sha = git_commit or "snapshot:" + stable_hash(manifest)
            config = self.embedder.config
            revision = stable_hash(commit_sha, manifest) if git_commit else commit_sha
            version = stable_hash(revision, CHUNKING_VERSION, json.dumps(asdict(config)))
            previous = self.snapshot(repo_id)
            if previous is not None and previous.version == version:
                snapshot = previous
                attempt = IndexDiagnostics(
                    scanner=attempt.scanner,
                    parser=previous.diagnostics.parser if previous.diagnostics else None,
                )
                self._store.metadata.save_job_diagnostics(job_id, version, attempt)
            else:
                snapshot = self._build_snapshot(
                    files, repo_id, version, commit_sha, config, job_id, attempt.scanner
                )
            # Immutable vector data is durable before the SQLite publication
            # transaction. Readers keep using the old captured in-memory snapshot.
            self._store.stage(repo_id, snapshot)
            with self._state_lock:
                repository = self._repos[repo_id].model_copy(
                    update={"active_index_version": version, "commit_sha": commit_sha},
                )
                completed = IndexJob(
                    job_id=job_id, repo_id=repo_id, status=JobStatus.COMPLETED, progress=1,
                )
                self._store.metadata.activate(repository, snapshot, completed)
                self._active[repo_id] = snapshot
                self._repos[repo_id] = repository
                self._jobs[job_id] = completed
                self._pending.pop(repo_id)
        except Exception as exc:
            if isinstance(exc, ImportProblem):
                message = str(exc)
            else:
                LOGGER.error("Indexing job %s failed (%s)", job_id, type(exc).__name__)
                message = "Indexing failed. Check the embedding backend and storage configuration."
            with self._state_lock:
                failed = IndexJob(
                    job_id=job_id,
                    repo_id=repo_id,
                    status=JobStatus.FAILED,
                    error=message,
                )
                self._jobs[job_id] = failed
                try:
                    if isinstance(exc, ImportProblem) and exc.report is not None:
                        self._store.metadata.save_job_diagnostics(
                            job_id, version, IndexDiagnostics(scanner=exc.report),
                        )
                    self._store.metadata.save_job(failed)
                except Exception:
                    LOGGER.error("Could not persist failed job %s; startup recovery is required", job_id)
                self._pending.pop(repo_id)
            if version is not None:
                try:
                    self._store.discard(repo_id, version)
                except Exception:
                    LOGGER.warning("Candidate vector cleanup deferred until restart")
            return

        try:
            self._store.cleanup()
        except Exception:
            # Publication already committed; cleanup must not turn success into failure.
            LOGGER.warning("Obsolete index cleanup deferred until restart")

    def _build_snapshot(
        self, files: dict[str, str], repo_id: str, version: str, commit_sha: str,
        config: EmbeddingConfig, job_id: str, scan_report: ScanReport | None = None,
    ) -> Snapshot:
        chunks: list[CodeChunk] = []
        diagnostics = DiagnosticCollector()
        try:
            for file_path, code in files.items():
                chunks.extend(chunk_python(
                    code, file_path=file_path, repo_id=repo_id, index_version=version,
                    commit_sha=commit_sha, diagnostics=diagnostics,
                ))
                if len(chunks) > MAX_CHUNKS:
                    raise ImportProblem("The repository contains too many Python chunks.")
        finally:
            report = diagnostics.report()
            combined = IndexDiagnostics(scanner=scan_report, parser=report)
            self._store.metadata.save_job_diagnostics(job_id, version, combined)
        report = diagnostics.report()
        if report.counts:
            LOGGER.warning("Parser diagnostics for job %s: %s", job_id, json.dumps({
                "counts": report.counts, "recorded": len(report.records),
                "truncated": report.truncated,
            }, sort_keys=True))
        self._update(job_id, JobStatus.EMBEDDING, 0.6)
        vectors: list[list[float]] = []
        # Release the model lock between batches so queries can still share it.
        for offset in range(0, len(chunks), 16):
            batch = [item.embedding_text for item in chunks[offset:offset + 16]]
            with self._embedding_lock:
                vectors.extend(self.embedder.embed_documents(batch))
        self._update(job_id, JobStatus.INDEXING, 0.9)
        return Snapshot(
            version, commit_sha, MappingProxyType(files),
            DenseIndex.build(chunks, vectors, config.dimension), config, CHUNKING_VERSION, combined,
        )
