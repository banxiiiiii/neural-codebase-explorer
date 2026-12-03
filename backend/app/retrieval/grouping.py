"""Shared deterministic candidate ranking and final symbol/range selection."""

from collections.abc import Iterable

from app.schemas.code_chunk import CodeChunk


def rank_hits(scored: Iterable[tuple[float, CodeChunk]], limit: int | None = None) -> list[tuple[float, CodeChunk]]:
    if limit is not None and limit < 1:
        return []
    ranked = sorted(scored, key=lambda hit: (
        -hit[0], hit[1].file_path, hit[1].start_line, hit[1].chunk_id,
    ))
    return ranked if limit is None else ranked[:limit]


def select_hits(scored: Iterable[tuple[float, CodeChunk]], top_k: int) -> list[tuple[float, CodeChunk]]:
    if top_k < 1:
        return []
    symbols = set()
    ranges = set()
    selected = []
    for score, chunk in rank_hits(scored):
        scope = chunk.repo_id, chunk.index_version
        symbol = (*scope, chunk.symbol_id)
        source_range = (*scope, chunk.file_path, chunk.start_line, chunk.end_line)
        if symbol in symbols or source_range in ranges:
            continue
        selected.append((score, chunk))
        symbols.add(symbol)
        ranges.add(source_range)
        if len(selected) == top_k:
            break
    return selected
