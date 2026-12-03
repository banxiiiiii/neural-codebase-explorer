"""Equal-weight reciprocal rank fusion of chunk rankings, then shared grouping."""

from collections import defaultdict
from collections.abc import Iterable

from app.retrieval.grouping import select_hits
from app.retrieval.results import search_result
from app.schemas.code_chunk import CodeChunk
from app.schemas.search import SearchResult

FUSION_VERSION = "chunk-rrf-v1"


def reciprocal_rank_fusion(
    rankings: Iterable[Iterable[CodeChunk]], top_k: int, *, rank_constant: int = 60,
) -> list[SearchResult]:
    if type(rank_constant) is not int or rank_constant < 0:
        raise ValueError("RRF rank constant must be a nonnegative integer")
    if top_k < 1:
        return []
    scores = defaultdict(float)
    chunks: dict[str, CodeChunk] = {}
    scope = None
    for ranking in rankings:
        seen = set()
        rank = 0
        for chunk in ranking:
            identity = (chunk.repo_id, chunk.index_version, chunk.commit_sha)
            if scope is None:
                scope = identity
            if identity != scope:
                raise ValueError("Fusion candidates must belong to one repository/version/commit")
            previous = chunks.get(chunk.chunk_id)
            if previous is not None and previous != chunk:
                raise ValueError("Conflicting data for one fusion chunk ID")
            chunks[chunk.chunk_id] = chunk
            if chunk.chunk_id in seen:
                continue
            seen.add(chunk.chunk_id)
            rank += 1
            scores[chunk.chunk_id] += 1.0 / (rank_constant + rank)
    selected = select_hits(((score, chunks[identifier]) for identifier, score in scores.items()), top_k)
    return [search_result(chunk, score) for score, chunk in selected]
