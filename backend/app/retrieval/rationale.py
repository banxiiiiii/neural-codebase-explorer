"""Exact initial score decomposition. No second query embedding or LLM call."""

from collections import defaultdict

from app.schemas.insights import Contribution, Rationale

FEATURES = (
    "BM25 reciprocal rank",
    "Dense reciprocal rank",
    "Hybrid score",
    "Symbol in query",
    "Neural score",
    "Neural enabled",
    "In hybrid list",
    "Original reciprocal rank",
)


def explain(request, results, snapshot, config, trace, session, ranking):
    parts = defaultdict(list)
    ids = {r.chunk_id for r in results}
    if request.mode == "lexical":
        for ordinal, term, score in snapshot.lexical.term_scores(request.query):
            cid = snapshot.lexical.chunks[ordinal].chunk_id
            if cid in ids:
                parts[cid].append(Contribution(name=term, value=score))
        for cid, rows in parts.items():
            rows.sort(key=lambda row: -row.value)
            if len(rows) > 8:
                parts[cid] = rows[:7] + [
                    Contribution(name="Other terms", value=sum(r.value for r in rows[7:]))
                ]
    elif (
        request.mode == "hybrid"
        and not (session and session.weights)
        and not (ranking and ranking.method == "neural")
    ):
        for name, limit in (
            ("dense", config.dense_candidates),
            ("lexical", config.lexical_candidates),
        ):
            method = "Dense" if name == "dense" else "BM25"
            for i, (_, chunk) in enumerate(trace[name][:limit], 1):
                if chunk.chunk_id in ids:
                    parts[chunk.chunk_id].append(
                        Contribution(name=f"{method} chunk #{i}", value=1 / (config.rrf_k + i))
                    )
    explanations = {}
    for hit in results:
        cid = hit.chunk_id
        method = request.mode
        total = hit.score
        original = None
        if session and session.weights:
            method = "adaptive"
            values = session.features[hit.symbol_id]
            original = round(1 / values[-1])
            parts[cid] = [
                Contribution(name=name, value=x * w)
                for name, x, w in zip(FEATURES, values, session.weights, strict=True)
                if x * w
            ]
            total = sum(row.value for row in parts[cid])
        elif ranking and ranking.method == "neural":
            method = "neural"
            original = ranking.original_ranks[cid]
        explanations[cid] = Rationale(
            method=method, total=total, original_rank=original, contributions=parts[cid]
        )
    return explanations
