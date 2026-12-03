from app.retrieval.dense import DenseIndex
from app.retrieval.grouping import select_hits
from app.schemas.code_chunk import CodeChunk


def chunk(identifier, symbol, start, end=None, kind="subchunk"):
    return CodeChunk(
        chunk_id=identifier, symbol_id=symbol, repo_id="repo", index_version="v",
        commit_sha="snapshot:v", file_path="sample.py", symbol_name=symbol,
        start_line=start, end_line=end or start, chunk_type=kind,
        code=f"# {identifier}", embedding_text="fixture", content_hash=identifier,
    )


def test_best_fragment_wins_before_top_k_and_backfills_other_symbols():
    first = chunk("a1", "A", 1)
    best = chunk("a2", "A", 10)
    other = chunk("b", "B", 20)
    selected = select_hits([(0.8, first), (0.9, best), (0.7, other)], 2)
    assert selected == [(0.9, best), (0.7, other)]
    assert select_hits([(0.8, first)], 0) == []


def test_identical_ranges_deduplicate_but_distinct_class_and_method_ranges_remain():
    cls = chunk("class", "C", 1, 100, "class")
    method = chunk("method", "C.run", 10, 20, "method")
    duplicate = chunk("duplicate", "Another", 10, 20)
    alternative = chunk("alternative", "Another", 30, 40)
    selected = select_hits([(0.7, cls), (0.9, method), (0.8, duplicate), (0.6, alternative)], 3)
    assert selected == [(0.9, method), (0.7, cls), (0.6, alternative)]


def test_ties_are_deterministic_and_grouping_never_combines_repository_versions():
    earlier = chunk("b", "A", 2)
    later = chunk("a", "A", 3)
    assert select_hits([(0.5, later), (0.5, earlier)], 2) == [(0.5, earlier)]
    foreign = earlier.model_copy(update={"repo_id": "other"})
    next_version = earlier.model_copy(update={"index_version": "next"})
    assert len(select_hits([(1.0, item) for item in (earlier, foreign, next_version)], 3)) == 3


def test_dense_retrieval_preserves_winning_snippet_location_and_score():
    items = [chunk("first", "A", 1), chunk("best", "A", 10), chunk("other", "B", 20)]
    dense = DenseIndex.build(items, [[0.8, 0.6], [1.0, 0.0], [0.6, 0.8]], 2)
    results = dense.search([1.0, 0.0], 2)
    assert [result.chunk_id for result in results] == ["best", "other"]
    assert results[0].start_line == 10
    assert results[0].code == items[1].code
    assert results[0].score == 1.0
