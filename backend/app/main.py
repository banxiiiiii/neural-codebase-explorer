import logging
import sqlite3
from contextlib import asynccontextmanager
from threading import Lock
from time import perf_counter

from fastapi import FastAPI, HTTPException, Query

from app import demo
from app.config import Settings
from app.exploration import routes as exploration_routes
from app.exploration.map import MapCache
from app.exploration.neighbors import neighbors
from app.ingestion.file_scanner import ImportProblem, SourceScanner, scan_python_report
from app.ingestion.git_manager import GitImporter
from app.learning import routes
from app.learning.active import suggest
from app.learning.service import Learning
from app.ml.adapter import trial
from app.ml.embedding_service import Embedder, make_embedder
from app.ml.evaluation import report
from app.ml.intent import classify
from app.ml.reranker import QwenReranker, Reranker
from app.ml.router import route
from app.ml.runtime import accelerator_memory
from app.native_picker import picker_router
from app.rag.provider import AnswerProvider, ProviderUnavailable
from app.rag.service import ExplanationBusy, ExplanationService, InvalidAnswer
from app.request_limits import RequestBodyLimit
from app.retrieval.comparison import compare
from app.retrieval.expansion import expand
from app.retrieval.rationale import explain
from app.retrieval.service import IncompatibleIndex, SearchService
from app.schemas.diagnostics import DiagnosticsResponse
from app.schemas.experiments import AdapterTrial, Expansion, ExpansionRequest
from app.schemas.explanation import AskRequest, AskResponse, ExplanationStatus
from app.schemas.repository import (
    ImportResponse,
    IndexJob,
    Repository,
    RepositoryImport,
    SourceFile,
)
from app.schemas.search import CompareRequest, Route, SearchRequest, SearchResponse, SimilarRequest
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
    reranker: Reranker | None = None,
    answer_provider: AnswerProvider | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    worker: IndexingWorker
    learning: Learning | None
    maps: MapCache
    service: SearchService
    scorer = reranker or (QwenReranker(settings.device) if settings.reranker else None)
    explanations = ExplanationService(settings.llm, answer_provider)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal worker, service, maps, learning
        demo.validate(settings)
        store = SnapshotStore(settings.data_dir, settings.workspace)
        try:
            worker = IndexingWorker(
                settings.workspace,
                embedder or make_embedder(settings.embedding_backend, settings.device),
                store=store,
                scanner=scanner,
                git_importer=git_importer,
            )
            maps = MapCache()
            service = SearchService(worker, settings.hybrid, scorer)
            try:
                try:
                    learning = Learning(settings.data_dir, service)
                except (sqlite3.Error, ValueError) as exc:
                    LOGGER.warning("Feedback store unavailable (%s)", type(exc).__name__)
                    learning = None
                try:
                    yield
                finally:
                    if learning is not None:
                        learning.close()
            finally:
                maps.close()
                worker.close()
        finally:
            store.close()

    app = FastAPI(title="Neural Codebase Explorer", version="0.1.0", lifespan=lifespan)
    app.add_middleware(RequestBodyLimit)
    app.add_middleware(demo.ModeGuard, demo=settings.demo)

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

    def learning_service():
        if learning is None:
            raise HTTPException(503, "Local feedback storage is unavailable. Use standard search.")
        return learning

    routes.register(app, active, learning_service)
    exploration_routes.register(app, active)
    adapter_lock = Lock()

    @app.post("/api/expand", response_model=Expansion)
    def expansion(body: ExpansionRequest):
        return expand(active(body.repo_id, body.index_version), body, worker)

    @app.post("/api/adapter", response_model=AdapterTrial)
    def adapter(body: CompareRequest):
        snapshot = active(body.repo_id, body.index_version)
        if snapshot.embedding != worker.embedder.config:
            raise HTTPException(409, "Embedding configuration changed. Reindex this repository.")
        engine = learning_service()
        if not adapter_lock.acquire(blocking=False):
            raise HTTPException(409, "Another adapter experiment is running. Retry shortly.")
        try:
            rows = engine.adapter_examples(
                engine.key(body.repo_id, snapshot), snapshot.version, body.query
            )
            vector = worker.embed_query(body.query)
            if not any(vector):
                raise HTTPException(422, "Enter a query with encodable terms.")
            return trial(snapshot, body, vector, rows, settings.demo)
        except HTTPException:
            raise
        except Exception as exc:
            LOGGER.error("Adapter experiment failed (%s)", type(exc).__name__)
            raise HTTPException(
                503, "Adapter experiment unavailable. Standard search is unchanged."
            ) from exc
        finally:
            adapter_lock.release()

    if settings.demo:
        demo.register(app, active, learning_service)
    else:
        app.include_router(picker_router(settings.workspace.resolve()))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "embedding_model": worker.embedder.config.model_id}

    @app.post("/api/repos", status_code=202)
    def import_repository(request: RepositoryImport) -> ImportResponse:
        try:
            if settings.demo and (
                request.source_type != "local" or request.source != "sample_python_repo"
            ):
                raise HTTPException(400, "Demo imports only the isolated sample.")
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

    @app.get("/api/repos/{repo_id}/map")
    def repository_map(repo_id: str, index_version: str, retry: bool = False):
        snapshot = active(repo_id, index_version)
        return {
            "repo_id": repo_id,
            "index_version": index_version,
            **maps.get(repo_id, snapshot, retry),
        }

    @app.post("/api/compare")
    def comparison(request: CompareRequest):
        return compare(service, request, active(request.repo_id, request.index_version)).response(
            request
        )

    @app.post("/api/similar")
    def similar(request: SimilarRequest):
        snapshot = active(request.repo_id, request.index_version)
        try:
            results = neighbors(snapshot.dense, request.symbol_id, request.top_k)
        except KeyError as exc:
            raise HTTPException(404, "Unknown symbol in this index.") from exc
        return dict(repo_id=request.repo_id, index_version=snapshot.version, results=results)

    app.get("/api/evaluation")(report)

    @app.get("/api/ml/status")
    def status():
        def details(model):
            config = getattr(model, "config", model)
            runtime = getattr(model, "runtime", None)
            return dict(
                model=getattr(config, "model_id", None),
                revision=getattr(config, "revision", None),
                dimension=getattr(config, "dimension", None),
                device=getattr(runtime, "device", None),
                fallback=getattr(runtime, "reason", None),
            )

        return {
            "demo": settings.demo,
            "learning": learning is not None,
            "cuda": accelerator_memory(),
            "encoder": details(worker.embedder),
            "reranker": details(scorer) if scorer else None,
        }

    def retrieve(request: SearchRequest, snapshot: Snapshot, trace=None):
        try:
            return service.retrieve(request, snapshot, trace=trace)
        except IncompatibleIndex as exc:
            raise HTTPException(
                409, "Embedding configuration changed. Reindex this repository."
            ) from exc
        except Exception as exc:
            LOGGER.error("Search failed (%s)", type(exc).__name__)
            raise HTTPException(503, "The embedding backend could not process the query.") from exc

    @app.post("/api/search", response_model_exclude_none=True)
    def search(request: SearchRequest) -> SearchResponse:
        if request.rerank and (request.mode != "hybrid" or scorer is None):
            raise HTTPException(400, "Reranking requires hybrid mode and a configured reranker.")
        start = perf_counter()
        snapshot = active(request.repo_id)
        session = None
        trace = {}
        intent = classify(request.query)
        decision = None
        if request.mode == "auto":
            if request.feedback or request.adaptive:
                raise HTTPException(400, "Feedback requires explicit hybrid mode.")
            decision = route(request.query, intent, snapshot.lexical.postings,
                             snapshot.embedding == worker.embedder.config)
            request = request.model_copy(update={"mode": decision.mode})
        if request.feedback or request.adaptive:
            if request.mode != "hybrid":
                raise HTTPException(400, "Feedback requires hybrid mode.")
            try:
                results, session, comparison = learning_service().search(request, snapshot)
                ranking = comparison.ranking
                trace = comparison.raw
            except IncompatibleIndex as exc:
                raise HTTPException(
                    409, "Embedding configuration changed. Reindex this repository."
                ) from exc
            except (RuntimeError, ValueError, sqlite3.Error) as exc:
                raise HTTPException(
                    503, "Adaptive search unavailable. Retry without feedback."
                ) from exc
        else:
            try:
                results, ranking = retrieve(request, snapshot, trace)
            except HTTPException as exc:
                if not decision or decision.mode == "lexical" or exc.status_code != 503:
                    raise
                decision = Route(mode="lexical", reason="Query encoding unavailable. Using BM25.")
                request = request.model_copy(update={"mode": "lexical"})
                results, ranking = retrieve(request, snapshot)
        confidence = session.confidence if session else None
        if confidence:
            confidence.simulated = settings.demo
        return SearchResponse(
            repo_id=request.repo_id,
            index_version=snapshot.version,
            query=request.query,
            intent=intent,
            route=decision,
            confidence=confidence,
            suggestion=suggest(session) if session else None,
            rationales=explain(request,results,snapshot,settings.hybrid,trace,session,ranking)
            if results else None,
            results=results,
            ranking=ranking,
            session=session.token if session else None,
            profile=session.profile if session else None,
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
        results, _ = retrieve(
            SearchRequest(
                repo_id=request.repo_id,
                query=request.question,
                mode=request.mode,
                top_k=request.top_k,
            ),
            snapshot,
        )
        try:
            return explanations.answer(request.repo_id, snapshot, request.question, results)
        except ExplanationBusy as exc:
            raise HTTPException(503, str(exc)) from exc
        except ProviderUnavailable as exc:
            raise HTTPException(
                503, "The local explanation service is unavailable. Search remains usable."
            ) from exc
        except InvalidAnswer as exc:
            raise HTTPException(
                502, "The explanation could not be validated against indexed evidence."
            ) from exc

    @app.get("/api/jobs/{job_id}/diagnostics")
    def job_diagnostics(job_id: str) -> DiagnosticsResponse:
        report = worker.job_diagnostics(job_id)
        if report is None:
            raise HTTPException(404, "Indexing job not found.")
        return report

    @app.get("/api/repos/{repo_id}/diagnostics")
    def snapshot_diagnostics(repo_id: str, index_version: str | None = None) -> DiagnosticsResponse:
        snapshot = active(repo_id, index_version)
        return DiagnosticsResponse(
            scope="snapshot",
            repo_id=repo_id,
            index_version=snapshot.version,
            report=snapshot.diagnostics,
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
