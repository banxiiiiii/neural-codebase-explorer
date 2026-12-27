"""Exact BM25 over the same captured embedding text/chunks used by dense retrieval."""

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.retrieval.grouping import rank_hits, select_hits
from app.retrieval.results import search_result
from app.retrieval.tokenization import tokenize
from app.schemas.code_chunk import CodeChunk
from app.schemas.search import SearchResult

K1 = 1.5
B = 0.75


@dataclass(frozen=True)
class BM25Index:
    chunks: tuple[CodeChunk, ...]
    lengths: tuple[int, ...]
    average_length: float
    postings: Mapping[str, tuple[tuple[int, int], ...]]

    @classmethod
    def build(cls, chunks: Iterable[CodeChunk]) -> "BM25Index":
        chunks = tuple(chunks)
        if len({(chunk.repo_id, chunk.index_version) for chunk in chunks}) > 1:
            raise ValueError("A lexical index must contain one repository/version")
        lengths = []
        postings = defaultdict(list)
        for ordinal, chunk in enumerate(chunks):
            counts = Counter(tokenize(chunk.embedding_text))
            lengths.append(sum(counts.values()))
            for term, count in counts.items():
                postings[term].append((ordinal, count))
        return cls(
            chunks, tuple(lengths), sum(lengths) / len(chunks) if chunks else 0.0,
            MappingProxyType({term: tuple(hits) for term, hits in postings.items()}),
        )

    def term_scores(self, query: str):
        # Query terms contribute once, in stable order for reproducible float addition.
        for term in sorted(set(tokenize(query))):
            hits = self.postings.get(term, ())
            if not hits:
                continue
            idf = math.log1p((len(self.chunks) - len(hits) + 0.5) / (len(hits) + 0.5))
            for ordinal, frequency in hits:
                norm = K1 * (1 - B + B * self.lengths[ordinal] / self.average_length)
                yield ordinal,term,idf * frequency * (K1 + 1) / (frequency + norm)

    def scored_chunks(self, query: str) -> list[tuple[float, CodeChunk]]:
        scores = defaultdict(float)
        for ordinal,_,score in self.term_scores(query):
            scores[ordinal]+=score
        return [(score, self.chunks[ordinal]) for ordinal, score in scores.items() if score > 0]

    def candidates(self, query: str, limit: int) -> list[tuple[float, CodeChunk]]:
        """Return bounded ungrouped matching candidates in deterministic rank order."""
        return rank_hits(self.scored_chunks(query), limit)

    def search(self, query: str, top_k: int) -> list[SearchResult]:
        ranked = select_hits(self.scored_chunks(query), top_k)
        return [search_result(chunk, score) for score, chunk in ranked]
