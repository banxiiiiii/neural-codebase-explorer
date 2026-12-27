"""Retrieval works on exactly one completed snapshot, including any retries."""

import math
from time import perf_counter

from app.ml.reranker import Reranker
from app.retrieval.hybrid import hybrid_search
from app.schemas.search import Ranking, SearchRequest
from app.storage.models import Snapshot


class IncompatibleIndex(Exception):
    pass


def rescore(engine: Reranker, query, pool, clock=perf_counter):
    start = clock()
    runtime = getattr(engine, "runtime", None)
    error = None
    try:
        scores = engine.score(query, pool) if pool else []
        if len(scores) != len(pool) or not all(math.isfinite(v) for v in scores):
            raise ValueError("Invalid scores")
        ordered = sorted(
            [r.model_copy(update={"score": float(s)}) for r, s in zip(pool, scores, strict=True)],
            key=lambda r: -r.score,
        )
    except Exception:
        ordered = pool
        error = "Neural scoring failed. Showing original hybrid results."
    return ordered, Ranking(
        method="hybrid" if error else "neural",
        device=getattr(runtime, "device", None),
        model=getattr(engine, "model_id", None),
        revision=getattr(engine, "revision", None),
        fallback=error or getattr(runtime, "reason", None),
        original_ranks={r.chunk_id: i for i, r in enumerate(pool, 1)},
        original_scores={r.chunk_id: r.score for r in pool},
        elapsed_ms=(clock() - start) * 1000,
    )


class SearchService:
    def __init__(self, worker, hybrid, reranker: Reranker | None):
        self.worker = worker
        self.hybrid = hybrid
        self.reranker = reranker

    def retrieve(self, request: SearchRequest, snapshot: Snapshot, *, trace=None):
        if request.mode == "lexical":
            return snapshot.lexical.search(request.query, request.top_k), None
        if snapshot.embedding != self.worker.embedder.config:
            raise IncompatibleIndex
        if not snapshot.dense.chunks:
            return [], None
        vector = self.worker.embed_query(request.query)
        if request.mode == "dense":
            return snapshot.dense.search(vector, request.top_k), None
        size = max(20, request.top_k) if request.rerank else request.top_k
        pool = hybrid_search(
            snapshot.dense, snapshot.lexical, vector, request.query, size, self.hybrid,trace=trace
        )
        if request.rerank:
            results, info = rescore(self.reranker, request.query, pool)
            return results[: request.top_k], info
        return pool, None
