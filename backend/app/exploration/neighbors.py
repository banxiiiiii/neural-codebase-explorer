"""Rank symbols in the original embedding space and preserve exact fragments."""

from app.exploration.symbols import symbols
from app.retrieval.grouping import select_hits
from app.retrieval.results import search_result


def neighbors(index, symbol_id, limit):
    items = symbols(index)
    seed = next((s for s in items if s.first.symbol_id == symbol_id), None)
    if seed is None:
        raise KeyError(symbol_id)
    if not any(seed.vector):
        return []

    def cosine(other):
        value = sum(x * y for x, y in zip(seed.vector, other, strict=True))
        return max(-1.0, min(1.0, value))

    originals = {(c.file_path, c.start_line, c.end_line) for c in seed.fragments}
    by_id = {c.chunk_id: v for c, v in zip(index.chunks, index.vectors, strict=True)}
    ranked = []
    for item in items:
        if item is seed or not any(item.vector):
            continue
        candidates = [
            c
            for c in item.fragments
            if any(by_id[c.chunk_id]) and (c.file_path, c.start_line, c.end_line) not in originals
        ]
        if candidates:
            closest = max(candidates, key=lambda c: cosine(by_id[c.chunk_id]))
            ranked.append((cosine(item.vector), closest))
    return [search_result(chunk, score) for score, chunk in select_hits(ranked, limit)]
