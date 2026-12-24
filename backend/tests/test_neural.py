from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_api import FIXTURE, import_repo, search, wait_for_job

from app.config import Settings
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.ml.runtime import Runtime
from app.retrieval.service import rescore
from app.schemas.search import SearchResult


class Reverse:
    def score(self, query, candidates):
        return list(range(len(candidates)))


def indexed(client):
    item = import_repo(client, FIXTURE.name)
    assert wait_for_job(client, item["job_id"], {"COMPLETED", "FAILED"})["status"] == "COMPLETED"
    return item["repo_id"]


@pytest.fixture
def explorer(tmp_path):
    with TestClient(
        create_app(
            Settings(workspace=FIXTURE.parent, data_dir=tmp_path),
            OfflineEmbedder(),
            reranker=Reverse(),
        )
    ) as client:
        yield client, indexed(client)


def test_neural_pool_and_original_ranks(explorer):
    client, repo = explorer
    original = search(client, repo, mode="hybrid", top_k=50).json()["results"]
    data = search(client, repo, mode="hybrid", rerank=True, top_k=1).json()
    assert data["results"][0]["chunk_id"] == original[-1]["chunk_id"]
    assert data["ranking"]["original_ranks"][original[-1]["chunk_id"]] == len(original)
    assert client.get("/api/ml/status").json()["encoder"]["dimension"] == 256


@pytest.mark.parametrize("scores", [[], [float("nan")], [1, 2]])
def test_fallback(scores):
    hit = SearchResult(
        chunk_id="1",
        symbol_id="1",
        file_path="f",
        symbol_name="s",
        commit_sha="version",
        start_line=1,
        end_line=1,
        code="pass",
        score=1,
    )
    results, info = rescore(SimpleNamespace(score=lambda *_: scores), "query", [hit])
    assert results == [hit] and info.fallback and info.method == "hybrid"


def test_device_retry():
    seen = []

    def run(device):
        seen.append(device)
        if device == "cuda":
            raise RuntimeError("out of memory")
        return [1, 2]

    runtime = Runtime(available=lambda: True)
    assert runtime.execute(run, lambda: seen.append("released")) == [1, 2]
    assert seen == ["cuda", "released", "cpu"]
    assert Runtime(available=lambda: False).execute(str, lambda: None) == "cpu"


def test_map_snapshot(explorer):
    from time import sleep

    client, repo = explorer
    version = search(client, repo).json()["index_version"]
    path = f"/api/repos/{repo}/map"
    assert client.get(path, params={"index_version": "old"}).status_code == 409
    for _ in range(50):
        body = client.get(path, params={"index_version": version}).json()
        if body["state"] == "ready":
            break
        sleep(0.01)
    assert body["points"]
    assert all("code" not in p and "vector" not in p for p in body["points"])
    assert client.get(path, params={"index_version": version}).json() == body


def test_map_groups_fragments():
    from test_grouping import chunk

    from app.exploration.map import build_map
    from app.retrieval.dense import DenseIndex

    chunks = [chunk("b", "A", 2), chunk("a", "A", 1), chunk("c", "B", 3)]
    index = DenseIndex.build(chunks, [[1, 0], [0, 1], [0, 0]], 2)
    result = build_map(SimpleNamespace(dense=index, embedding=OfflineEmbedder.config))
    assert [p["chunk_id"] for p in result["points"]] == ["a", "c"]
    assert all(p["cluster"] == -1 for p in result["points"])


def test_neighbors_same_version(explorer):
    client, repo = explorer
    data = search(client, repo).json()
    first = data["results"][0]
    payload = dict(repo_id=repo, index_version=data["index_version"], symbol_id=first["symbol_id"])
    hits = client.post("/api/similar", json=payload).json()["results"]
    assert hits and all(h["symbol_id"] != first["symbol_id"] for h in hits)
    assert client.post("/api/similar", json=dict(payload, symbol_id="foreign")).status_code == 404
    assert client.post("/api/similar", json=dict(payload, index_version="v1")).status_code == 409


def test_closest_fragment():
    from test_grouping import chunk

    from app.exploration.neighbors import neighbors
    from app.retrieval.dense import DenseIndex

    index = DenseIndex.build(
        [chunk("a", "A", 1), chunk("b", "B", 2), chunk("c", "B", 3), chunk("d", "D", 1)],
        [[1, 0], [0, 1], [1, 0], [1, 0]],
        2,
    )
    assert [h.chunk_id for h in neighbors(index, "A", 5)] == ["c"]


def test_compare_parity_and_single_encoding(explorer, monkeypatch):
    from test_api import QUERY

    client, repo = explorer
    version = search(client, repo).json()["index_version"]
    calls = []
    encode = OfflineEmbedder.embed_query

    def tracked(self, q):
        calls.append(q)
        return encode(self, q)

    monkeypatch.setattr(OfflineEmbedder, "embed_query", tracked)
    body = dict(repo_id=repo, index_version=version, query=QUERY, top_k=3)
    result = client.post("/api/compare", json=body).json()
    assert calls == [QUERY]
    for mode in ("lexical", "dense", "hybrid", "neural"):
        expected = search(
            client,
            repo,
            mode="hybrid" if mode == "neural" else mode,
            rerank=mode == "neural",
            top_k=3,
        ).json()
        assert result["columns"][mode] == expected["results"]
    assert client.post("/api/compare", json=dict(body, index_version="old")).status_code == 409
    monkeypatch.setattr(OfflineEmbedder, "embed_query", lambda *_: 1 / 0)
    partial = client.post("/api/compare", json=body).json()
    assert list(partial["columns"]) == ["lexical"]


def test_runtime_pool_restarts_on_cpu(monkeypatch):
    from app.ml.reranker import QwenReranker

    engine = QwenReranker()
    engine.runtime.available = lambda: True
    attempts = []
    monkeypatch.setattr(engine, "_load", lambda _: None)

    def batch(q, pool, device):
        attempts.append((device, engine.batch_size, len(pool)))
        if device == "cuda":
            raise RuntimeError("CUDA out of memory")
        return [0.1] * len(pool)

    monkeypatch.setattr(engine, "_score_all", batch)
    assert engine.score("question", [1, 2, 3, 4]) == [0.1] * 4
    assert attempts == [("cuda", 4, 4), ("cuda", 2, 4), ("cuda", 1, 4), ("cpu", 1, 4)]
    assert engine.runtime.reason and engine.runtime.device == "cpu"


def test_full_map_limit_and_missing_projection():
    from test_grouping import chunk

    from app.exploration.map import build_map
    from app.retrieval.dense import DenseIndex

    def data(count):
        chunks = [chunk(str(i), str(i), i + 1) for i in range(count)]
        index = DenseIndex.build(chunks, [[1, i] for i in range(count)], 2)
        return SimpleNamespace(dense=index, embedding=OfflineEmbedder.config)

    def projection(vectors):
        return [(i, i, 0) for i in range(len(vectors))]

    full = build_map(data(2000), projection)
    assert len(full["points"]) == 2000
    assert all(p["projected"] for p in full["points"])
    assert build_map(data(0), projection)["points"] == []
    assert len(build_map(data(1), projection)["points"]) == 1
    assert build_map(data(10), lambda _: 1 / 0)["method"].startswith("Projection unavailable")


def test_empty_and_tied_pools():
    hit = SearchResult(
        chunk_id="1",
        symbol_id="1",
        file_path="f",
        symbol_name="s",
        commit_sha="v",
        start_line=1,
        end_line=1,
        code="pass",
        score=0.5,
    )
    pool = [hit, hit.model_copy(update={"chunk_id": "2"})]
    scorer = SimpleNamespace(score=lambda q, p: [0.5] * len(p))
    assert rescore(scorer, "test", pool)[0] == pool
    assert rescore(scorer, "test", [])[0] == []
