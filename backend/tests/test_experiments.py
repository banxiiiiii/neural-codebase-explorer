from threading import RLock
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_api import FIXTURE
from test_neural import indexed

from app.config import Settings
from app.exploration.impact import predict
from app.learning.feedback import query_digest
from app.learning.service import Learning
from app.main import create_app
from app.ml.adapter import agreement, fit, project
from app.ml.embedding_service import OfflineEmbedder
from app.ml.graph_sage import aggregate, examples, train_graph
from app.retrieval.tokenization import tokenize


def test_adapter_isolates_live_examples(monkeypatch):
    monkeypatch.setattr("app.learning.service.monotonic", lambda: 10)
    store = SimpleNamespace(split_ordinals=lambda _: {query_digest(str(i)): i for i in range(7)})

    def session(i, **kwargs):
        base = dict(
            query_id=query_digest(str(i)),
            key="repo",
            version="v",
            expires=12,
            query=[1, 0],
            votes={"a": 1, "b": -1},
            vectors={"a": [1, 0], "b": [0, 1]},
        )
        return SimpleNamespace(**(base | kwargs))

    learning = SimpleNamespace(
        lock=RLock(),
        store=store,
        sessions={
            "included": session(0),
            "expired": session(1, expires=10),
            "foreign": session(2, key="other"),
            "old": session(3, version="old"),
            "current": session(4),
            "partial": session(5, votes={"a": 1}),
            "repeat": session(0, query=[0, 1]),
            "zero": session(6, query=[0, 0]),
        },
    )
    rows = Learning.adapter_examples(learning, "repo", "v", "   4 ")
    assert rows == [(0, ([0, 1], [[1, 0]], [[0, 1]]))]


def test_sage_mean_and_valid_negative_sampling():
    features = np.array([[1.0], [2.0], [9.0], [0.0]])
    result = aggregate(features, [(0, 1), (1, 2)])
    assert result.tolist() == [[1.0, 2.0], [2.0, 5.0], [9.0, 2.0], [0.0, 0.0]]
    graph = {i: {(i + 1) % 12, (i - 1) % 12} for i in range(12)}
    edges, links, other = examples(list(graph), graph)
    assert len(links) == len(other) == 12
    assert not set(edges) & set(other)
    assert len(set(other)) == 12
    assert examples(list(graph), graph) == (edges, links, other)
    model = train_graph(SimpleNamespace(facts={}, imports={}))
    assert model.learned is None and model.metrics["validation"] == 0


def test_reverse_paths_stop_at_three_and_avoid_cycles(monkeypatch):
    graph = {i: {(i + 1) % 5: {"called by"}, (i - 1) % 5: {"calls"}} for i in range(5)}
    monkeypatch.setattr("app.exploration.impact.adjacency", lambda _: graph)
    monkeypatch.setattr("app.exploration.impact.source", lambda i: i)
    monkeypatch.setattr("app.exploration.impact.cosine", lambda *_: 0.4)
    count, rows = predict(SimpleNamespace(facts={i: i for i in graph}), 0, "signature", 2)
    assert count == 3 and len(rows) == 2
    assert [r["path"][-1]["source"] for r in rows] == [1, 2]


def test_contrastive_update_learns_and_preserves_base_vectors():
    query = np.array([1.0, 0.0, 0.0])
    examples = [(query, [[0.0, 1.0, 0.0]], [[1.0, 0.0, 0.0]])] * 8
    weights = fit(examples)
    assert agreement(examples) == 0 and agreement(examples, weights) == 1
    assert np.linalg.norm(project(query, weights)) == pytest.approx(1)
    assert query.tolist() == [1.0, 0.0, 0.0]
    assert all(np.array_equal(a, b) for a, b in zip(weights, fit(examples), strict=True))


@pytest.mark.parametrize("broken", [False, True])
def test_expansion_and_adapter_are_explicit_trials(tmp_path, broken):
    class Encoder(OfflineEmbedder):
        def embed_query(self, text):
            if broken:
                raise RuntimeError("failed")
            return super().embed_query(text)

    with TestClient(
        create_app(Settings(workspace=FIXTURE.parent, data_dir=tmp_path), Encoder())
    ) as client:
        repo = indexed(client)
        request = dict(repo_id=repo, query="observations")
        original = client.post("/api/search", json=dict(**request, mode="lexical")).json()
        body = dict(**request, index_version=original["index_version"])
        trial = client.post("/api/expand", json=dict(**body, max_terms=2)).json()
        assert trial["baseline"] == original["results"]
        assert 1 <= len(trial["terms"]) <= 2
        assert not set(trial["terms"]) & set(tokenize(request["query"]))
        assert bool(trial["dense_seeds"]) != broken
        assert trial["results"]
        assert client.post("/api/expand", json=dict(body, max_terms=6)).status_code == 422
        adapted = client.post("/api/adapter", json=body)
        if broken:
            assert adapted.status_code == 503
        else:
            assert adapted.json()["state"] == "collecting" and not adapted.json()["results"]
        assert (
            client.get(
                "/api/rankers", params={"repo_id": repo, "index_version": body["index_version"]}
            ).json()["votes"]
            == 0
        )
