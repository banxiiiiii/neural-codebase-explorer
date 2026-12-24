"""One request, one embedding and one pair of raw candidate lists."""

from dataclasses import dataclass
from time import perf_counter

from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.grouping import rank_hits, select_hits
from app.retrieval.results import search_result
from app.retrieval.service import rescore
from app.schemas.search import Ranking


@dataclass
class Comparison:
    columns: dict
    timings: dict
    unavailable: dict
    vector: list
    raw: dict
    ranking: Ranking | None = None

    def response(self, request):
        return dict(
            repo_id=request.repo_id,
            index_version=request.index_version,
            columns=self.columns,
            timings=self.timings,
            unavailable=self.unavailable,
        )


def compare(service, request, snapshot, clock=perf_counter, *, neural=True):
    start = clock()
    k = request.top_k
    query = request.query
    settings = service.hybrid
    cols, times, failures, raw = {}, {}, {}, {}
    result = Comparison(cols, times, failures, [], raw)

    def capture(name, scored):
        ranked = rank_hits(scored)
        raw[name] = ranked
        cols[name] = [
            search_result(c, s if name == "lexical" else max(-1, min(1, s)))
            for s, c in select_hits(ranked, k)
        ]

    capture("lexical", snapshot.lexical.scored_chunks(query))
    times["lexical"] = (clock() - start) * 1000
    try:
        if snapshot.embedding != service.worker.embedder.config:
            failures["dense"] = "Reindex to use the configured encoder."
            return result
        try:
            before = clock()
            if snapshot.dense.chunks:
                result.vector = service.worker.embed_query(query)
            times["encoding"] = (clock() - before) * 1000
            before = clock()
            capture("dense", snapshot.dense.scored_chunks(result.vector) if result.vector else [])
            times["dense"] = (clock() - before) * 1000
        except Exception:
            failures["dense"] = "Query encoding unavailable."
            return result
        before = clock()
        pool = reciprocal_rank_fusion(
            (
                [c for _, c in raw["dense"][: settings.dense_candidates]],
                [c for _, c in raw["lexical"][: settings.lexical_candidates]],
            ),
            max(k, 20),
            rank_constant=settings.rrf_k,
        )
        cols["hybrid"] = pool[:k]
        times["fusion"] = (clock() - before) * 1000
        if neural and service.reranker:
            ordered, info = rescore(service.reranker, query, pool, clock)
            result.ranking = info
            times["neural"] = info.elapsed_ms
            if info.method == "neural":
                cols["neural"] = ordered[:k]
            else:
                failures["neural"] = "Neural scoring failed."
        else:
            failures["neural"] = "Reranker disabled."
        return result
    finally:
        if "dense" in failures:
            failures.update(hybrid="Requires dense results.", neural="Requires hybrid results.")
        times["total"] = (clock() - start) * 1000
