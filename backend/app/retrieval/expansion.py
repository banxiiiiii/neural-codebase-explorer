"""Query expansion with bounded pseudo-relevance feedback on indexed symbol names."""

import math
from collections import defaultdict

from app.retrieval.grouping import select_hits
from app.retrieval.results import search_result
from app.retrieval.tokenization import tokenize

STOP = {"self", "init", "main", "module", "class", "test", "get", "set", "new", "str", "repr"}


def propose(index, query, lists, limit):
    exclude = set(tokenize(query)) | STOP
    scores = defaultdict(float)
    for hits in lists:
        for rank, hit in enumerate(hits, 1):
            for term in sorted(set(tokenize(hit.symbol_name)) - exclude):
                freq = len(index.postings.get(term, ()))
                if freq and 3 <= len(term) <= 64 and term.isidentifier():
                    scores[term] += math.log1p(len(index.chunks) / freq) / rank
    return sorted(scores, key=lambda t: (-scores[t], t))[:limit]


def expand(snapshot, request, worker):
    query = request.query
    index = snapshot.lexical
    baseline = index.search(query, max(5, request.top_k))
    dense = []
    if snapshot.embedding == worker.embedder.config and snapshot.dense.chunks:
        try:
            vector = worker.embed_query(query)
            dense = [h for h in snapshot.dense.search(vector, 5) if h.score > 0]
        except Exception:
            # An unavailable query encoder leaves lexical feedback intact.
            dense = []
    terms = propose(index, query, (baseline[:5], dense), request.max_terms)
    scores = defaultdict(float)
    for i, _, value in index.term_scores(query):
        scores[i] += value
    # Only credit the selected term itself. Tokenizing a compound again could
    # accidentally double an original query term or introduce unlisted terms.
    for i, term, value in index.term_scores(" ".join(terms)):
        if term in terms:
            scores[i] += 0.4 * value
    ranked = select_hits(((v, index.chunks[i]) for i, v in scores.items()), request.top_k)
    return dict(
        repo_id=request.repo_id,
        index_version=snapshot.version,
        terms=terms,
        dense_seeds=len(dense),
        baseline=baseline[: request.top_k],
        results=[search_result(c, s) for s, c in ranked],
    )
