import logging
import sqlite3
from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI, HTTPException, Query

from app.config import Settings
from app.ingestion.file_scanner import ImportProblem, SourceScanner, scan_python_report
from app.ingestion.git_manager import GitImporter
from app.ml.embedding_service import Embedder, make_embedder
from app.rag.provider import AnswerProvider, ProviderUnavailable
from app.rag.service import ExplanationBusy, ExplanationService, InvalidAnswer
from app.request_limits import RequestBodyLimit
from app.retrieval.hybrid import hybrid_search
from app.schemas.diagnostics import DiagnosticsResponse
from app.schemas.explanation import AskRequest, AskResponse, ExplanationStatus
from app.schemas.repository import (
    ImportResponse,
    IndexJob,
    Repository,
    RepositoryImport,
    SourceFile,
)
from app.schemas.search import SearchRequest, SearchResponse
from app.storage.models import Snapshot
from app.storage.store import SnapshotStore
from app.workers.indexing_worker import IndexBusy, IndexingWorker

LOGGER = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    *,
    scanner: SourceScanner = scan_python_report,
    git_importer: GitImporter | None = None,
    answer_provider: AnswerProvider | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    worker: IndexingWorker
    explanations = ExplanationService(settings.llm, answer_provider)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal worker
        store = SnapshotStore(settings.data_dir, settings.workspace)
        try:
            worker = IndexingWorker(
                settings.workspace, embedder or make_embedder(settings.embedding_backend),
                store=store, scanner=scanner, git_importer=git_importer,
            )
            try:
                yield
            finally:
                worker.close()
        finally:
            store.close()

    app = FastAPI(title="Neural Codebase Explorer", version="0.1.0", lifespan=lifespan)
    app.add_middleware(RequestBodyLimit)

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
        try:
            return worker.enqueue(request.source, request.source_type)
        except ImportProblem as exc:
            raise HTTPException(400, str(exc)) from exc
        except IndexBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except sqlite3.Error as exc:
            LOGGER.error("Could not persist import request (%s)", type(exc).__name__)
            raise HTTPException(503, "Storage could not accept this indexing job.") from exc

    @app.get("/api/repos")
    def list_repositories() -> list[Repository]:
        return worker.repositories()

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str) -> IndexJob:
        state = worker.job(job_id)
        if state is None:
            raise HTTPException(404, "Indexing job not found.")
        return state

    def retrieve(request: SearchRequest, snapshot: Snapshot):
        if request.rerank:
            raise HTTPException(400, "Reranking is not yet supported.")
        if request.mode != "lexical" and snapshot.embedding != worker.embedder.config:
            raise HTTPException(409, "Embedding configuration changed. Reindex this repository.")
        if request.mode == "lexical":
            results = snapshot.lexical.search(request.query, request.top_k)
        else:
            try:
                if not snapshot.dense.chunks:
                    results = []
                else:
                    vector = worker.embed_query(request.query)
                    results = (
                        hybrid_search(snapshot.dense, snapshot.lexical, vector, request.query,
                                      request.top_k, settings.hybrid)
                        if request.mode == "hybrid"
                        else snapshot.dense.search(vector, request.top_k)
                    )
            except Exception as exc:
                LOGGER.error("Search embedding failed (%s)", type(exc).__name__)
                raise HTTPException(503, "The embedding backend could not process the query.") from exc
        return results

    @app.post("/api/search")
    def search(request: SearchRequest) -> SearchResponse:
        if request.rerank:
            raise HTTPException(400, "Reranking is not yet supported.")
        start = perf_counter()
        snapshot = active(request.repo_id)
        results = retrieve(request, snapshot)
        return SearchResponse(
            repo_id=request.repo_id,
            index_version=snapshot.version,
            query=request.query,
            results=results,
            latency_ms=(perf_counter() - start) * 1000,
        )

    @app.get("/api/explanations")
    def explanation_status() -> ExplanationStatus:
        return explanations.status()

    @app.post("/api/ask")
    def ask(request: AskRequest) -> AskResponse:
        if not explanations.status().enabled:
            raise HTTPException(503, explanations.status().message)
        snapshot = active(request.repo_id, request.index_version)
        results = retrieve(SearchRequest(repo_id=request.repo_id, query=request.question,
                                         mode=request.mode, top_k=request.top_k), snapshot)
        try:
            return explanations.answer(request.repo_id, snapshot, request.question, results)
        except ExplanationBusy as exc:
            raise HTTPException(503, str(exc)) from exc
        except ProviderUnavailable as exc:
            raise HTTPException(503, "The local explanation service is unavailable. Search remains usable.") from exc
        except InvalidAnswer as exc:
            raise HTTPException(502, "The explanation could not be validated against indexed evidence.") from exc

    @app.get("/api/jobs/{job_id}/diagnostics")
    def job_diagnostics(job_id: str) -> DiagnosticsResponse:
        report = worker.job_diagnostics(job_id)
        if report is None:
            raise HTTPException(404, "Indexing job not found.")
        return report

    @app.get("/api/repos/{repo_id}/diagnostics")
    def snapshot_diagnostics(repo_id: str, index_version: str | None = None) -> DiagnosticsResponse:
        snapshot = active(repo_id, index_version)
        return DiagnosticsResponse(scope="snapshot", repo_id=repo_id,
                                   index_version=snapshot.version, report=snapshot.diagnostics)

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
