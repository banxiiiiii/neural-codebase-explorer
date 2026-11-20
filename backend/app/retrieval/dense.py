import math
from array import array
from dataclasses import dataclass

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

    def search(self, vector: list[float], top_k: int) -> list[SearchResult]:
        query = normalize(vector, self.dimension)
        if not any(query):
            return []
        ranked = sorted(
            (
                (sum(a * b for a, b in zip(row, query, strict=True)), chunk)
                for row, chunk in zip(self.vectors, self.chunks, strict=True)
                if any(row)
            ),
            key=lambda hit: (-hit[0], hit[1].file_path, hit[1].start_line, hit[1].chunk_id),
        )
        return [
            SearchResult(
                chunk_id=chunk.chunk_id,
                symbol_id=chunk.symbol_id,
                file_path=chunk.file_path,
                symbol_name=chunk.symbol_name,
                commit_sha=chunk.commit_sha,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                code=chunk.code,
                score=max(-1.0, min(1.0, score)),
            )
            for score, chunk in ranked[:top_k]
        ]
