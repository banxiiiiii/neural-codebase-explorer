import logging
from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI, HTTPException, Query

from app.config import Settings
from app.ingestion.file_scanner import ImportProblem
from app.ml.embedding_service import Embedder, make_embedder
from app.schemas.repository import (
    ImportResponse,
    IndexJob,
    Repository,
    RepositoryImport,
    SourceFile,
)
from app.schemas.search import SearchRequest, SearchResponse
from app.workers.indexing_worker import IndexBusy, IndexingWorker, Snapshot

LOGGER = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, embedder: Embedder | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    worker: IndexingWorker

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal worker
        worker = IndexingWorker(
            settings.workspace, embedder or make_embedder(settings.embedding_backend)
        )
        try:
            yield
        finally:
            worker.close()

    app = FastAPI(title="Neural Codebase Explorer", version="0.1.0", lifespan=lifespan)

    def active(repo_id: str, version: str | None = None) -> Snapshot:
        try:
            snapshot = worker.snapshot(repo_id)
        except KeyError as exc:
            raise HTTPException(404, "Repository not found.") from exc
        if snapshot is None:
            raise HTTPException(409, "This repository does not have a completed index.")
        if version is not None and version != snapshot.version:
            raise HTTPException(409, "The index changed. Run your search again.")
        return snapshot

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "embedding_model": worker.embedder.config.model_id}

    @app.post("/api/repos", status_code=202)
    def import_repository(request: RepositoryImport) -> ImportResponse:
        if request.source_type != "local":
            raise HTTPException(400, "Only local imports are available.")
        try:
            return worker.enqueue(request.source)
        except ImportProblem as exc:
            raise HTTPException(400, str(exc)) from exc
        except IndexBusy as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get("/api/repos")
    def list_repositories() -> list[Repository]:
        return worker.repositories()

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str) -> IndexJob:
        state = worker.job(job_id)
        if state is None:
            raise HTTPException(404, "Indexing job not found.")
        return state

    @app.post("/api/search")
    def search(request: SearchRequest) -> SearchResponse:
        if request.mode != "dense" or request.rerank:
            raise HTTPException(400, "Only dense search is available in this version.")
        start = perf_counter()
        snapshot = active(request.repo_id)
        try:
            results = (
                snapshot.dense.search(worker.embed_query(request.query), request.top_k)
                if snapshot.dense.chunks
                else []
            )
        except Exception as exc:
            LOGGER.error("Search embedding failed (%s)", type(exc).__name__)
            raise HTTPException(503, "The embedding backend could not process the query.") from exc
        return SearchResponse(
            repo_id=request.repo_id,
            index_version=snapshot.version,
            query=request.query,
            results=results,
            latency_ms=(perf_counter() - start) * 1000,
        )

    @app.get("/api/repos/{repo_id}/files")
    def files(repo_id: str) -> list[str]:
        return list(active(repo_id).files)

    @app.get("/api/repos/{repo_id}/source")
    def source(
        repo_id: str,
        path: str = Query(min_length=1, max_length=4096),
        index_version: str | None = None,
    ) -> SourceFile:
        snapshot = active(repo_id, index_version)
        # Only exact captured path keys are accepted. Source reads never touch the worktree.
        if path not in snapshot.files:
            raise HTTPException(404, "Source file not found in this index.")
        return SourceFile(
            file_path=path,
            index_version=snapshot.version,
            commit_sha=snapshot.commit_sha,
            code=snapshot.files[path],
        )

    return app


app = create_app()
