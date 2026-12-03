import math
from array import array
from dataclasses import dataclass

from app.retrieval.grouping import rank_hits, select_hits
from app.retrieval.results import search_result
from app.schemas.code_chunk import CodeChunk
from app.schemas.search import SearchResult


def normalize(vector: list[float], dimension: int) -> array:
    if len(vector) != dimension or not all(math.isfinite(value) for value in vector):
        raise ValueError("Invalid embedding")
    length = math.hypot(*vector)
    if not math.isfinite(length):
        raise ValueError("Invalid embedding norm")
    return array("f", (value / length if length else 0.0 for value in vector))


@dataclass(frozen=True)
class DenseIndex:
    chunks: tuple[CodeChunk, ...]
    vectors: tuple[array, ...]
    dimension: int

    @classmethod
    def build(
        cls, chunks: list[CodeChunk], vectors: list[list[float]], dimension: int
    ) -> "DenseIndex":
        if len(chunks) != len(vectors):
            raise ValueError("Expected one embedding per chunk")
        return cls(tuple(chunks), tuple(normalize(row, dimension) for row in vectors), dimension)

    def scored_chunks(self, vector: list[float]) -> list[tuple[float, CodeChunk]]:
        query = normalize(vector, self.dimension)
        if not any(query):
            return []
        return [
            (sum(a * b for a, b in zip(row, query, strict=True)), chunk)
            for row, chunk in zip(self.vectors, self.chunks, strict=True) if any(row)
        ]

    def candidates(self, vector: list[float], limit: int) -> list[tuple[float, CodeChunk]]:
        """Rank chunks before grouping for fusion; keep every eligible fragment."""
        return rank_hits(self.scored_chunks(vector), limit)

    def search(self, vector: list[float], top_k: int) -> list[SearchResult]:
        ranked = select_hits(self.scored_chunks(vector), top_k)
        return [
            search_result(chunk, max(-1.0, min(1.0, score)))
            for score, chunk in ranked
        ]

    @classmethod
    def restore(cls, chunks: tuple[CodeChunk, ...], vectors: list[list[float]],
                dimension: int) -> "DenseIndex":
        if len(chunks) != len(vectors):
            raise ValueError("Expected one stored embedding per chunk")
        for row in vectors:
            normalize(row, dimension)  # Validate finite values and dimensions.
            if any(row) and not math.isclose(math.hypot(*row), 1.0, abs_tol=1e-5):
                raise ValueError("Stored embedding is not normalized")
        return cls(chunks, tuple(array("f", row) for row in vectors), dimension)
