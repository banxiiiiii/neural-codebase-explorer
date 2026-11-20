import json
import logging
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from types import MappingProxyType
from uuid import uuid4

from app.ingestion.chunker import CHUNKING_VERSION, chunk_python, stable_hash
from app.ingestion.file_scanner import ImportProblem, resolve_repository, scan_python
from app.ml.embedding_service import Embedder, EmbeddingConfig
from app.retrieval.dense import DenseIndex
from app.schemas.code_chunk import CodeChunk
from app.schemas.repository import ImportResponse, IndexJob, JobStatus, Repository

LOGGER = logging.getLogger(__name__)
TERMINAL = {JobStatus.COMPLETED, JobStatus.FAILED}
MAX_REPOSITORIES = 8
MAX_JOB_HISTORY = 32
MAX_CHUNKS = 2000


class IndexBusy(ValueError):
    pass


@dataclass(frozen=True)
class Snapshot:
    version: str
    commit_sha: str
    files: Mapping[str, str]
    dense: DenseIndex
    embedding: EmbeddingConfig
    chunking_version: str


class IndexingWorker:
    def __init__(self, workspace: Path, embedder: Embedder) -> None:
        self.workspace = workspace.resolve()
        self.embedder = embedder
        self._state_lock = Lock()
        self._embedding_lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="nce-indexer")
        self._repos: dict[str, Repository] = {}
        self._jobs: dict[str, IndexJob] = {}
        self._active: dict[str, Snapshot] = {}
        self._pending: dict[str, str] = {}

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

    def enqueue(self, source: str) -> ImportResponse:
        path = resolve_repository(self.workspace, source)
        relative = path.relative_to(self.workspace).as_posix()
        repo_id = stable_hash(str(self.workspace), relative)
        with self._state_lock:
            if repo_id in self._pending:
                return ImportResponse(repo_id=repo_id, job_id=self._pending[repo_id])
            if repo_id not in self._repos:
                if len(self._repos) >= MAX_REPOSITORIES:
                    raise IndexBusy("The repository limit for this session has been reached.")
                self._repos[repo_id] = Repository(
                    repo_id=repo_id,
                    source_type="local",
                    display_name=path.name,
                    source=relative,
                )
            if len(self._jobs) >= MAX_JOB_HISTORY:
                oldest = next(key for key, job in self._jobs.items() if job.status in TERMINAL)
                del self._jobs[oldest]
            job_id = uuid4().hex
            self._jobs[job_id] = IndexJob(
                job_id=job_id,
                repo_id=repo_id,
                status=JobStatus.QUEUED,
                progress=0,
            )
            self._pending[repo_id] = job_id
            self._executor.submit(self._index, path, repo_id, job_id)
        return ImportResponse(repo_id=repo_id, job_id=job_id)

    def _update(self, job_id: str, status: JobStatus, progress: float) -> None:
        with self._state_lock:
            self._jobs[job_id] = self._jobs[job_id].model_copy(
                update={"status": status, "progress": progress},
            )

    def _index(self, path: Path, repo_id: str, job_id: str) -> None:
        try:
            self._update(job_id, JobStatus.SCANNING, 0.1)
            files = scan_python(self.workspace, path)
            self._update(job_id, JobStatus.PARSING, 0.3)
            manifest = json.dumps({key: stable_hash(code) for key, code in files.items()})
            commit_sha = "snapshot:" + stable_hash(manifest)
            config = self.embedder.config
            version = stable_hash(commit_sha, CHUNKING_VERSION, json.dumps(asdict(config)))
            chunks: list[CodeChunk] = []
            for file_path, code in files.items():
                chunks.extend(
                    chunk_python(
                        code,
                        file_path=file_path,
                        repo_id=repo_id,
                        index_version=version,
                        commit_sha=commit_sha,
                    )
                )
                if len(chunks) > MAX_CHUNKS:
                    raise ImportProblem("The repository contains too many Python definitions.")
            self._update(job_id, JobStatus.EMBEDDING, 0.6)
            vectors: list[list[float]] = []
            # Release the model lock between batches so searches can still share it.
            for offset in range(0, len(chunks), 16):
                batch = [item.embedding_text for item in chunks[offset : offset + 16]]
                with self._embedding_lock:
                    vectors.extend(self.embedder.embed_documents(batch))
            self._update(job_id, JobStatus.INDEXING, 0.9)
            dense = DenseIndex.build(chunks, vectors, config.dimension)
            snapshot = Snapshot(
                version,
                commit_sha,
                MappingProxyType(files),
                dense,
                config,
                CHUNKING_VERSION,
            )
        except Exception as exc:
            if isinstance(exc, ImportProblem):
                message = str(exc)
            else:
                LOGGER.error("Indexing job %s failed (%s)", job_id, type(exc).__name__)
                message = "Indexing failed. Check the embedding backend and server configuration."
            with self._state_lock:
                self._jobs[job_id] = IndexJob(
                    job_id=job_id,
                    repo_id=repo_id,
                    status=JobStatus.FAILED,
                    error=message,
                )
                self._pending.pop(repo_id)
            return

        with self._state_lock:
            self._active[repo_id] = snapshot
            self._repos[repo_id] = self._repos[repo_id].model_copy(
                update={"active_index_version": version, "commit_sha": commit_sha},
            )
            self._jobs[job_id] = IndexJob(
                job_id=job_id,
                repo_id=repo_id,
                status=JobStatus.COMPLETED,
                progress=1,
            )
            self._pending.pop(repo_id)
