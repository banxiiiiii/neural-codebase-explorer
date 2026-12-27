"""Compose two candidate rankers over one captured corpus; no encoding or storage I/O."""

from dataclasses import dataclass

from app.retrieval.dense import DenseIndex
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.lexical import BM25Index
from app.schemas.search import SearchResult


@dataclass(frozen=True)
class HybridConfig:
    dense_candidates: int = 50
    lexical_candidates: int = 50
    rrf_k: int = 60

    def __post_init__(self) -> None:
        for name in ("dense_candidates", "lexical_candidates"):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= 2000:
                raise ValueError(f"{name} must be an integer between 1 and 2000")
        if type(self.rrf_k) is not int or not 0 <= self.rrf_k <= 1000:
            raise ValueError("rrf_k must be an integer between 0 and 1000")


def hybrid_search(
    dense: DenseIndex, lexical: BM25Index, vector: list[float], query: str, top_k: int,
    config: HybridConfig, *, trace=None,
) -> list[SearchResult]:
    if dense.chunks != lexical.chunks:
        raise ValueError("Hybrid rankers must use the same captured chunks")
    dense_hits = dense.candidates(vector, config.dense_candidates)
    lexical_hits = lexical.candidates(query, config.lexical_candidates)
    if trace is not None:
        trace.update(dense=dense_hits, lexical=lexical_hits)
    return reciprocal_rank_fusion(
        ([chunk for _, chunk in dense_hits], [chunk for _, chunk in lexical_hits]),
        top_k, rank_constant=config.rrf_k,
    )
