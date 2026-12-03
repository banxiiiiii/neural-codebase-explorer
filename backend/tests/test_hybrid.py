from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_lexical import chunk
from test_persistence import index

from app.config import Settings
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.retrieval.dense import DenseIndex
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.hybrid import HybridConfig, hybrid_search
from app.retrieval.lexical import BM25Index


def test_rrf_matches_one_based_formula_and_combines_agreement_without_raw_scores():
    a, b, c = (chunk(name, "fixture") for name in ("a", "b", "c"))
    results = reciprocal_rank_fusion(([a, b], [b, c]), 3)
    assert [hit.chunk_id for hit in results] == ["b", "a", "c"]
    assert [hit.score for hit in results] == pytest.approx([1 / 62 + 1 / 61, 1 / 61, 1 / 62])
    assert results[0].code == b.code and results[0].commit_sha == b.commit_sha
    assert reciprocal_rank_fusion(([a], [a]), 1)[0].score == 2 / 61
    assert reciprocal_rank_fusion(([a], [a]), 1, rank_constant=0)[0].score == 2


def test_duplicates_count_once_per_ranker_and_unique_ranks_have_no_gaps():
    a, b = (chunk(name, "fixture") for name in ("a", "b"))
    results = reciprocal_rank_fusion(([a, a, b], [a, b, b]), 10)
    assert [hit.score for hit in results] == pytest.approx([2 / 61, 2 / 62])
    assert reciprocal_rank_fusion(([], [a, b]), 10) == reciprocal_rank_fusion(([a, b], []), 10)
    assert reciprocal_rank_fusion(([], []), 10) == []
    assert reciprocal_rank_fusion(([a], [a]), 0) == []


def test_symbol_votes_are_not_merged_across_different_fragments():
    a1 = chunk("a1", "fixture", symbol="A", start=1)
    a2 = chunk("a2", "fixture", symbol="A", start=20)
    b = chunk("b", "fixture", start=40)
    results = reciprocal_rank_fusion(([a1, b], [a2, b]), 3)
    assert [hit.chunk_id for hit in results] == ["b", "a1"]
    assert results[0].score == 2 / 62
    assert results[1].score == 1 / 61


def test_final_ties_exact_ranges_and_distinct_class_method_overlap():
    cls = chunk("class", "fixture", symbol="C", path="module.py", start=1).model_copy(
        update={"end_line": 100, "chunk_type": "class"})
    method = chunk("method", "fixture", symbol="C.run", path="module.py", start=10).model_copy(
        update={"end_line": 20, "chunk_type": "method"})
    duplicate = method.model_copy(update={"chunk_id": "duplicate", "symbol_id": "other"})
    results = reciprocal_rank_fusion(([cls, method], [duplicate]), 5)
    assert [hit.chunk_id for hit in results] == ["class", "duplicate"]
    # Symmetric rank totals use the shared source-location/ID tie break.
    results = reciprocal_rank_fusion(([method, cls], [cls, method]), 2)
    assert [hit.chunk_id for hit in results] == ["class", "method"]


@pytest.mark.parametrize("update", [
    {"repo_id": "foreign"}, {"index_version": "other"}, {"commit_sha": "different"},
])
def test_fusion_rejects_mixed_repository_version_or_commit(update):
    a = chunk("a", "fixture")
    with pytest.raises(ValueError, match="one repository/version/commit"):
        reciprocal_rank_fusion(([a], [a.model_copy(update=update)]), 2)


def test_fusion_rejects_conflicting_data_for_same_chunk_id():
    a = chunk("a", "fixture")
    with pytest.raises(ValueError, match="Conflicting data"):
        reciprocal_rank_fusion(([a], [a.model_copy(update={"code": "fabricated"})]), 2)


@pytest.mark.parametrize("constant", [-1, 1.5, True])
def test_invalid_rank_constants_are_rejected(constant):
    with pytest.raises(ValueError, match="nonnegative integer"):
        reciprocal_rank_fusion(([], []), 1, rank_constant=constant)


def test_candidates_are_ranked_before_grouping_and_windows_limit_fusion_inputs():
    items = [chunk("a1", "noise noise", symbol="A", path="a.py", start=1),
             chunk("a2", "target target", symbol="A", path="a.py", start=20),
             chunk("b", "target other", path="b.py", start=40)]
    dense = DenseIndex.build(items, [[1, 0], [0.8, 0.6], [0, 1]], 2)
    lexical = BM25Index.build(items)
    assert [item.chunk_id for _, item in dense.candidates([1, 0], 3)] == ["a1", "a2", "b"]
    assert [item.chunk_id for item in dense.search([1, 0], 3)] == ["a1", "b"]
    assert [item.chunk_id for _, item in lexical.candidates("target", 3)] == ["a2", "b"]
    results = hybrid_search(dense, lexical, [1, 0], "target", 3, HybridConfig())
    assert [hit.chunk_id for hit in results] == ["a2", "b"]
    assert results[0].score == 1 / 62 + 1 / 61
    assert results[0].start_line == 20 and results[0].code == items[1].code
    small = hybrid_search(dense, lexical, [1, 0], "target", 3,
                          HybridConfig(dense_candidates=1, lexical_candidates=1))
    assert [hit.chunk_id for hit in small] == ["a1"]
    assert small[0].score == 1 / 61  # Separate fragments never pool symbol votes.


def test_zero_vectors_or_no_lexical_matches_use_only_the_available_rank_list():
    items = [chunk("a", "target"), chunk("b", "filler")]
    dense = DenseIndex.build(items, [[1, 0], [0, 1]], 2)
    lexical = BM25Index.build(items)
    lexical_only = hybrid_search(dense, lexical, [0, 0], "target", 3, HybridConfig())
    assert [hit.chunk_id for hit in lexical_only] == ["a"]
    assert lexical_only[0].score == 1 / 61
    dense_only = hybrid_search(dense, lexical, [1, 0], "absent", 3, HybridConfig())
    assert [hit.chunk_id for hit in dense_only] == ["a", "b"]
    assert hybrid_search(dense, lexical, [0, 0], "absent", 3, HybridConfig()) == []
    with pytest.raises(ValueError, match="same captured chunks"):
        hybrid_search(dense, BM25Index.build([items[0]]), [1, 0], "target", 3, HybridConfig())


@pytest.mark.parametrize("values", [
    {"dense_candidates": 0}, {"dense_candidates": 2001}, {"dense_candidates": True},
    {"lexical_candidates": 0}, {"lexical_candidates": 2001}, {"lexical_candidates": 1.5},
    {"rrf_k": -1}, {"rrf_k": 1001}, {"rrf_k": True},
])
def test_hybrid_configuration_rejects_out_of_budget_or_noninteger_values(values):
    with pytest.raises(ValueError, match="must be an integer"):
        HybridConfig(**values)


def test_environment_configures_bounded_candidates_and_rank_constant(monkeypatch):
    for name in ("NCE_DENSE_CANDIDATES", "NCE_LEXICAL_CANDIDATES", "NCE_RRF_K"):
        monkeypatch.delenv(name, raising=False)
    assert Settings.from_env().hybrid == HybridConfig(50, 50, 60)
    monkeypatch.setenv("NCE_DENSE_CANDIDATES", "7")
    monkeypatch.setenv("NCE_LEXICAL_CANDIDATES", "11")
    monkeypatch.setenv("NCE_RRF_K", "10")
    assert Settings.from_env().hybrid == HybridConfig(7, 11, 10)
    monkeypatch.setenv("NCE_DENSE_CANDIDATES", "0")
    with pytest.raises(ValueError, match="dense_candidates"):
        Settings.from_env()


class FixtureEncoder(OfflineEmbedder):
    """Original two-dimensional semantic fixture; no pretrained downloads."""
    fail_query = False
    fail_documents = False
    query_calls = 0

    def __init__(self):
        super().__init__()
        self.config = replace(self.config, dimension=2, model_id="original-hybrid-fixture")

    def embed_documents(self, texts):
        if self.fail_documents:
            raise RuntimeError("controlled document failure")
        return [[1, 0] if "semantic_route" in text else [0.6, 0.8] for text in texts]

    def embed_query(self, text):
        self.query_calls += 1
        if self.fail_query:
            raise RuntimeError("controlled query failure")
        return [1, 0]


def search(client, repo_id, mode="hybrid", **values):
    return client.post("/api/search", json={"repo_id": repo_id, "query": "rarekeyword",
                                           "mode": mode, **values})


def sources(files):
    files.clear()
    files.update({"semantic.py": "def semantic_route(): return True\n",
                  "exact.py": "def rarekeyword(): return 42\n"})


def test_http_hybrid_combines_modes_preserves_sources_and_obeys_configuration(capture):
    settings, files, _, scanner = capture
    sources(files)
    encoder = FixtureEncoder()
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        dense = search(client, ids["repo_id"], "dense").json()
        lexical = search(client, ids["repo_id"], "lexical").json()
        hybrid = search(client, ids["repo_id"]).json()
        assert dense["results"][0]["symbol_name"] == "semantic_route"
        assert lexical["results"][0]["symbol_name"] == "rarekeyword"
        assert hybrid["results"][0]["symbol_name"] == "rarekeyword"
        assert hybrid["results"][0]["score"] == 1 / 62 + 1 / 61
        assert encoder.query_calls == 2
        assert dense["index_version"] == lexical["index_version"] == hybrid["index_version"]
        for hit in hybrid["results"]:
            preview = client.get(f"/api/repos/{ids['repo_id']}/source", params={
                "path": hit["file_path"], "index_version": hybrid["index_version"],
            }).json()
            assert hit["commit_sha"] == preview["commit_sha"]
            assert hit["code"] == "\n".join(preview["code"].split("\n")[hit["start_line"] - 1:hit["end_line"]])
        assert search(client, "missing").status_code == 404
        assert search(client, ids["repo_id"], query=" ").status_code == 422
        assert search(client, ids["repo_id"], top_k=51).status_code == 422
        assert search(client, ids["repo_id"], rerank=True).status_code == 400

    changed = replace(settings, hybrid=HybridConfig(1, 1, 0))
    with TestClient(create_app(changed, encoder, scanner=scanner)) as client:
        small = search(client, ids["repo_id"]).json()
        assert small["index_version"] == hybrid["index_version"]
        assert len(small["results"]) == 2 and all(hit["score"] == 1 for hit in small["results"])


def test_query_failure_and_changed_encoder_do_not_silently_degrade_to_lexical(capture):
    settings, files, _, scanner = capture
    sources(files)
    encoder = FixtureEncoder()
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        encoder.fail_query = True
        assert search(client, ids["repo_id"]).status_code == 503
        assert search(client, ids["repo_id"], "lexical").status_code == 200
    encoder.config = replace(encoder.config, revision="changed")
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        assert search(client, ids["repo_id"]).status_code == 409
        assert search(client, ids["repo_id"], "dense").status_code == 409
        assert search(client, ids["repo_id"], "lexical").status_code == 200


def test_restart_reindex_and_failed_candidate_preserve_correct_hybrid_snapshot(capture):
    settings, files, _, scanner = capture
    sources(files)
    encoder = FixtureEncoder()
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = search(client, ids["repo_id"]).json()
        files["exact.py"] = "def newerneedle(): return 43\n"
        encoder.fail_documents = True
        _, job = index(client)
        assert job["status"] == "FAILED"
        assert search(client, ids["repo_id"]).json()["results"] == original["results"]
        encoder.fail_documents = False
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        current = search(client, ids["repo_id"], query="newerneedle").json()
        assert current["index_version"] != original["index_version"]
        assert current["results"][0]["symbol_name"] == "newerneedle"
        assert client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": "exact.py", "index_version": original["index_version"],
        }).status_code == 409

    def no_scan(*args):
        raise AssertionError("Restart must restore the hybrid corpus")

    encoder.fail_documents = True
    with TestClient(create_app(settings, encoder, scanner=no_scan)) as client:
        restored = search(client, ids["repo_id"], query="newerneedle").json()
        assert restored["results"] == current["results"]
        assert restored["index_version"] == current["index_version"]


def test_inflight_hybrid_query_uses_one_snapshot_during_activation(capture):
    settings, files, _, scanner = capture
    sources(files)
    entered, release = Event(), Event()

    class BlockingQuery(FixtureEncoder):
        def embed_query(self, text):
            entered.set()
            assert release.wait(5)
            return super().embed_query(text)

    with TestClient(create_app(settings, BlockingQuery(), scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = client.get("/api/repos").json()[0]["active_index_version"]
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(search, client, ids["repo_id"])
            try:
                assert entered.wait(5)
                files.clear()  # Empty reindex can publish without the held query encoder lock.
                _, job = index(client)
                assert job["status"] == "COMPLETED"
                assert client.get("/api/repos").json()[0]["active_index_version"] != original
            finally:
                release.set()
            response = pending.result(timeout=5)
        assert response.status_code == 200
        assert response.json()["index_version"] == original
        assert response.json()["results"][0]["symbol_name"] == "rarekeyword"
        assert search(client, ids["repo_id"]).json()["results"] == []


def test_repository_scope_is_applied_before_hybrid_candidate_ranking(capture):
    settings, files, _, scanner = capture
    sources(files)
    (settings.workspace / "other").mkdir()

    def by_repo(root, path):
        return files.copy() if path.name == "repo" else {"foreign.py": "def foreignneedle(): return True\n"}

    with TestClient(create_app(settings, FixtureEncoder(), scanner=by_repo)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        other = client.post("/api/repos", json={"source": "other"}).json()
        from test_api import wait_for_job
        assert wait_for_job(client, other["job_id"], {"COMPLETED", "FAILED"})["status"] == "COMPLETED"
        assert {hit["symbol_name"] for hit in search(client, ids["repo_id"]).json()["results"]} == {
            "rarekeyword", "semantic_route",
        }
        assert {hit["symbol_name"] for hit in search(client, other["repo_id"]).json()["results"]} == {"foreignneedle"}
