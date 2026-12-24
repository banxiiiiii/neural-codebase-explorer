from collections import defaultdict
from dataclasses import dataclass

from app.retrieval.dense import DenseIndex, normalize
from app.schemas.code_chunk import CodeChunk


@dataclass(frozen=True)
class Symbol:
    fragments: tuple[CodeChunk, ...]
    vector: tuple[float, ...]

    @property
    def first(self):
        return self.fragments[0]


def symbols(index: DenseIndex) -> list[Symbol]:
    groups = defaultdict(list)
    for chunk, vector in zip(index.chunks, index.vectors, strict=True):
        groups[chunk.symbol_id].append((chunk, vector))
    result = []
    for _, rows in sorted(groups.items()):
        chunks, vectors = zip(*rows, strict=True)
        total = [sum(col) for col in zip(*vectors, strict=True)]
        result.append(
            Symbol(
                tuple(sorted(chunks, key=lambda c: (c.start_line, c.chunk_id))),
                tuple(normalize(total, index.dimension)),
            )
        )
    return result
