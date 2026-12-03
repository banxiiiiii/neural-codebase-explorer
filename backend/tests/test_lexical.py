import math
from dataclasses import replace
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_api import wait_for_job
from test_persistence import index

from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.retrieval.lexical import BM25Index
from app.retrieval.tokenization import tokenize
from app.schemas.code_chunk import CodeChunk


def chunk(identifier, text, *, symbol=None, path=None, start=1):
    return CodeChunk(
        chunk_id=identifier, symbol_id=symbol or identifier, repo_id="repo", index_version="v1",
        commit_sha="snapshot:v1", file_path=path or identifier + ".py", symbol_name=symbol or identifier,
        start_line=start, end_line=start, chunk_type="function", code="# " + identifier,
        embedding_text=text, content_hash=identifier,
    )


@pytest.mark.parametrize("text,expected", [
    ("normalize_inputs normalizeInputs", ["normalize_inputs", "normalize", "inputs",
                                         "normalizeinputs", "normalize", "inputs"]),
    ("HTTPServer2", ["httpserver2", "http", "server", "2"]),
    ("src/Forecast_Config.py", ["src", "forecast_config", "forecast", "config", "py"]),
    ("__init__", ["__init__", "init"]),
    ("CAFÉ cafe\u0301 ＡＰＩ", ["café", "café", "api"]),
    ("name name", ["name", "name"]),
    ("_ ___ # / . ()", []),
])
def test_code_query_tokenization(text, expected):
    assert tokenize(text) == expected


def test_bm25_scores_match_hand_calculated_frequency_length_and_idf_formula():
    items = [chunk("a", "rare common common"), chunk("b", "common"), chunk("c", "other other")]
    lexical = BM25Index.build(items)
    results = lexical.search("rare common", 10)
    assert [result.chunk_id for result in results] == ["a", "b"]
    # N=3, avgdl=2, k1=1.5, b=.75; a has length 3, tf(rare)=1, tf(common)=2.
    rare_idf = math.log(1 + 2.5 / 1.5)
    common_idf = math.log(1 + 1.5 / 2.5)
    expected_a = rare_idf * 2.5 / (1 + 1.5 * (0.25 + 0.75 * 3 / 2))
    expected_a += common_idf * 5 / (2 + 1.5 * (0.25 + 0.75 * 3 / 2))
    expected_b = common_idf * 2.5 / (1 + 1.5 * (0.25 + 0.75 * 1 / 2))
    assert [result.score for result in results] == pytest.approx([expected_a, expected_b])
    assert results[0].score > 1  # BM25 scores are not clamped to cosine's range.
    assert lexical.search("common rare", 10) == results


def test_frequency_saturation_and_length_normalization_affect_ranking():
    lexical = BM25Index.build([chunk("once", "target filler filler"),
                               chunk("twice", "target target filler")])
    assert [hit.chunk_id for hit in lexical.search("target", 2)] == ["twice", "once"]
    lexical = BM25Index.build([chunk("long", "target " + "filler " * 20), chunk("short", "target")])
    assert [hit.chunk_id for hit in lexical.search("target", 2)] == ["short", "long"]
    assert lexical.search("target target", 2) == lexical.search("target", 2)
    assert all(math.isfinite(hit.score) and hit.score > 0 for hit in lexical.search("filler", 2))


def test_empty_no_match_and_common_terms_never_emit_zero_score_fillers():
    assert BM25Index.build([]).search("anything", 10) == []
    assert BM25Index.build([chunk("punctuation", "!!!")]).search("anything", 10) == []
    lexical = BM25Index.build([chunk("a", "shared"), chunk("b", "shared")])
    assert lexical.search("___ .", 10) == []
    assert lexical.search("absent", 10) == []
    assert lexical.search("shared", 0) == []
    assert len(lexical.search("shared", 10)) == 2
    assert all(hit.score > 0 for hit in lexical.search("shared", 10))


def test_grouping_retains_best_fragment_and_backfills_with_original_source_metadata():
    items = [chunk("a1", "target filler filler", symbol="A", start=2),
             chunk("a2", "target target target", symbol="A", start=10),
             chunk("b", "target filler filler", symbol="B", start=20)]
    results = BM25Index.build(items).search("target", 2)
    assert [hit.chunk_id for hit in results] == ["a2", "b"]
    assert (results[0].start_line, results[0].end_line, results[0].code) == (10, 10, "# a2")
    assert results[0].symbol_id == "A" and results[0].commit_sha == "snapshot:v1"
    duplicate = items[1].model_copy(update={"chunk_id": "duplicate", "symbol_id": "other"})
    assert len(BM25Index.build([items[1], duplicate]).search("target", 10)) == 1


def test_ties_and_rebuild_are_deterministic_and_cannot_mix_repository_versions():
    items = [chunk("z", "same", path="b.py"), chunk("a", "same", path="a.py")]
    expected = BM25Index.build(items).search("same", 10)
    assert [hit.chunk_id for hit in expected] == ["a", "z"]
    assert BM25Index.build(reversed(items)).search("same", 10) == expected
    with pytest.raises(TypeError):
        BM25Index.build(items).postings["injected"] = ()
    for update in ({"repo_id": "foreign"}, {"index_version": "other"}):
        with pytest.raises(ValueError, match="one repository/version"):
            BM25Index.build([items[0], items[1].model_copy(update=update)])


class NoQueryEncoder(OfflineEmbedder):
    def embed_query(self, text):
        raise AssertionError("Lexical search must never call a query encoder")


def lexical_query(client, repo_id, query, **overrides):
    return client.post("/api/search", json={"repo_id": repo_id, "query": query,
                                           "mode": "lexical", **overrides})


def test_lexical_http_matches_identifiers_paths_and_natural_language_without_encoding(capture):
    settings, files, _, scanner = capture
    files.clear()
    files.update({
        "forecast_config.py": 'def normalize_inputs(values):\n    """Prepare forecast data."""\n    return values\n',
        "cache.py": "def HTTPServer2Cache(): return 42\n",
    })
    with TestClient(create_app(settings, NoQueryEncoder(), scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        for query, filename in [("normalize_inputs", "forecast_config.py"), ("normalize inputs", "forecast_config.py"),
                                ("forecast_config.py", "forecast_config.py"), ("http server 2", "cache.py"),
                                ("prepare data", "forecast_config.py")]:
            response = lexical_query(client, ids["repo_id"], query)
            assert response.status_code == 200, response.text
            data = response.json()
            hit = data["results"][0]
            assert hit["file_path"] == filename
            preview = client.get(f"/api/repos/{ids['repo_id']}/source", params={
                "path": filename, "index_version": data["index_version"],
            }).json()
            assert hit["code"] == "\n".join(preview["code"].split("\n")[hit["start_line"] - 1:hit["end_line"]])
            assert hit["commit_sha"] == preview["commit_sha"]
        assert lexical_query(client, ids["repo_id"], "not_in_the_original_fixture").json()["results"] == []
        assert lexical_query(client, ids["repo_id"], "!!!").json()["results"] == []
        assert lexical_query(client, ids["repo_id"], " ").status_code == 422
        assert lexical_query(client, "missing", "target").status_code == 404
        assert lexical_query(client, ids["repo_id"], "target", top_k=51).status_code == 422
        assert lexical_query(client, ids["repo_id"], "target", rerank=True).status_code == 400
        assert lexical_query(client, ids["repo_id"], "target", mode="unsupported").status_code == 422


def test_restart_rebuild_uses_stored_chunks_and_works_with_changed_encoder(capture):
    settings, _, _, scanner = capture
    with TestClient(create_app(settings, NoQueryEncoder(), scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = lexical_query(client, ids["repo_id"], "normalize inputs").json()

    class NoDocumentEncoder(NoQueryEncoder):
        def embed_documents(self, texts):
            raise AssertionError("Restart must restore source/chunks without document encoding")

    def no_scan(*args):
        raise AssertionError("Lexical rebuild must not scan the worktree")

    encoder = NoDocumentEncoder()
    encoder.config = replace(encoder.config, revision="changed")
    with TestClient(create_app(settings, encoder, scanner=no_scan)) as client:
        restored = lexical_query(client, ids["repo_id"], "normalize inputs").json()
        assert restored["results"] == original["results"]
        assert restored["index_version"] == original["index_version"]
        assert client.post("/api/search", json={"repo_id": ids["repo_id"], "query": "inputs"}).status_code == 409


def test_reindex_and_failure_keep_lexical_source_and_version_isolated(capture):
    settings, files, _, scanner = capture

    class FailingDocuments(NoQueryEncoder):
        fail = False

        def embed_documents(self, texts):
            if self.fail:
                raise RuntimeError("controlled indexing failure")
            return super().embed_documents(texts)

    encoder = FailingDocuments()
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = lexical_query(client, ids["repo_id"], "normalize_inputs").json()
        files["fixture.py"] = "def replacement_fluxneedle(): return 42\n"
        encoder.fail = True
        _, job = index(client)
        assert job["status"] == "FAILED"
        assert lexical_query(client, ids["repo_id"], "normalize_inputs").json()["results"] == original["results"]
        assert lexical_query(client, ids["repo_id"], "replacement_fluxneedle").json()["results"] == []
        encoder.fail = False
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        newer = lexical_query(client, ids["repo_id"], "replacement_fluxneedle").json()
        assert newer["index_version"] != original["index_version"]
        assert newer["results"][0]["symbol_name"] == "replacement_fluxneedle"
        assert lexical_query(client, ids["repo_id"], "normalize_inputs").json()["results"] == []
        assert client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": "fixture.py", "index_version": original["index_version"],
        }).status_code == 409


def test_repository_isolation_and_empty_completed_indexes(capture):
    settings, files, _, scanner = capture
    (settings.workspace / "other").mkdir()

    def capture_by_repository(root, path):
        return files.copy() if path.name == "repo" else {}

    with TestClient(create_app(settings, NoQueryEncoder(), scanner=capture_by_repository)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        other = client.post("/api/repos", json={"source": "other"}).json()
        assert wait_for_job(client, other["job_id"], {"COMPLETED", "FAILED"})["status"] == "COMPLETED"
        assert lexical_query(client, ids["repo_id"], "normalize_inputs").json()["results"]
        assert lexical_query(client, other["repo_id"], "normalize_inputs").json()["results"] == []


def test_pending_reindex_serves_previous_lexical_snapshot_and_new_repo_returns_409(capture):
    settings, files, _, scanner = capture
    entered, release = Event(), Event()
    block = False

    def controlled(*args):
        if block:
            entered.set()
            assert release.wait(5)
        return scanner(*args)

    with TestClient(create_app(settings, NoQueryEncoder(), scanner=controlled)) as client:
        block = True
        try:
            ids = client.post("/api/repos", json={"source": "repo"}).json()
            assert entered.wait(5)
            assert lexical_query(client, ids["repo_id"], "normalize_inputs").status_code == 409
        finally:
            release.set()
        assert wait_for_job(client, ids["job_id"], {"COMPLETED", "FAILED"})["status"] == "COMPLETED"
        original = lexical_query(client, ids["repo_id"], "normalize_inputs").json()
        entered.clear()
        release.clear()
        files["fixture.py"] = "def replacement_symbol(): return 42\n"
        try:
            client.post("/api/repos", json={"source": "repo"})
            assert entered.wait(5)
            current = lexical_query(client, ids["repo_id"], "normalize_inputs").json()
            assert current["results"] == original["results"] and current["index_version"] == original["index_version"]
        finally:
            release.set()


def test_real_split_symbol_returns_tail_fragment_and_exact_inclusive_preview(capture):
    from app.storage.store import SnapshotStore

    settings, files, _, scanner = capture
    code = "def prepare():\n" + "".join(f"    item_{number} = {number}\n" for number in range(85))
    code += "    nebulatailneedle = 42\n    return nebulatailneedle\n"
    files.clear()
    files["long.py"] = code
    with TestClient(create_app(settings, NoQueryEncoder(), scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        response = lexical_query(client, ids["repo_id"], "nebulatailneedle").json()
        [hit] = response["results"]
        assert hit["symbol_name"] == "prepare" and hit["start_line"] > 1
        preview = client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": "long.py", "index_version": response["index_version"],
        }).json()
        assert preview["code"] == code
        assert hit["code"] == "\n".join(code.split("\n")[hit["start_line"] - 1:hit["end_line"]])
    store = SnapshotStore(settings.data_dir, settings.workspace)
    try:
        restored = store.load(ids["repo_id"], response["index_version"])
        assert restored.lexical.chunks is restored.dense.chunks
        assert len(restored.lexical.chunks) > len(response["results"])
        assert [hit.model_dump() for hit in restored.lexical.search("nebulatailneedle", 10)] == response["results"]
    finally:
        store.close()
