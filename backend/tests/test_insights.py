import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_api import FIXTURE, search
from test_neural import Reverse, indexed

from app.benchmark.artifacts import load_queries
from app.benchmark.evaluation import evaluate
from app.config import PROJECT_ROOT, Settings
from app.learning.active import suggest
from app.learning.confidence import estimate
from app.learning.store import LearningStore
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.retrieval.hybrid import HybridConfig


def test_report_preserves_provenance_and_omits_private_inputs(tmp_path):
    experiments = PROJECT_ROOT / "experiments"
    source = evaluate(
        experiments / "results/provisional-jina",
        load_queries(experiments / "dataset.jsonl"),
        tmp_path / "scores",
        include_drafts=True,
    )
    with TestClient(
        create_app(Settings(workspace=FIXTURE.parent, data_dir=tmp_path / "app"), OfflineEmbedder())
    ) as client:
        data = client.get("/api/evaluation").json()
        assert data["status"] == source["label_status"] == "PROVISIONAL_DRAFT_LABELS"
        assert data["run"] == source["run_fingerprint"]
        assert data["retrieval"]["all"] == source["summary"]
        assert data["retrieval"]["test"] == source["groups"]["split"]["test"]
        assert data["intent"]["accuracy"] == 0.84 and sum(map(sum, data["intent"]["matrix"])) == 50
        assert data["runtime"]["cpu_seconds"] >= 0
        assert "query_id" not in json.dumps(data) and "session" not in json.dumps(data)


def test_confidence_groups_isolate_snapshot_query_and_scorer(tmp_path):
    store = LearningStore(tmp_path / "votes.sqlite3")

    def impression(token, query, rank, version="a", neural=0):
        session = SimpleNamespace(
            key="repo",
            query_id=query,
            version=version,
            profile=None,
            token=token,
            order=["x", "y"],
            features={"x": [0, 0, 0, 0, 0, neural, 1, rank], "y": [0, 0, 0, 0, 0, neural, 1, 0.2]},
        )
        store.vote(session, "x", 1)
        store.vote(session, "y", -1)
        return session

    try:
        impression("old", "first", 0.25)
        impression("latest", "first", 0.5)
        impression("different", "second", 1, version="b")
        impression("neural", "third", 1, neural=1)
        current = impression("now", "fourth", 1)
        store.groups("repo")
        groups = store.calibration_groups(current)
        assert len(groups) == 1 and groups[0][1] == [(0.5, 1), (0.2, 0)]
    finally:
        store.db.close()


def test_validation_and_insufficient_history_suppress_estimates():
    groups = [(i, [(1, 1), (0.5, 0)] if i % 5 else [(1, 0), (0.5, 1)]) for i in range(30)]
    features = {"example": [1]}
    cold = estimate(groups[:-1], features)
    assert cold.state == "collecting" and not cold.estimates
    failed = estimate(groups, features)
    assert (
        failed.state == "inconclusive" and failed.brier > failed.baseline and not failed.estimates
    )


def test_active_selection_disagreement_margin_and_exhaustion():
    s = SimpleNamespace(
        features={"a": [1, 0.1, 0.03], "b": [0.5, 0.5, 0.02], "c": [0.3, 0.3, 0.019]},
        order=["a", "b", "c"],
        votes={},
        confidence=None,
    )
    assert suggest(s).symbol_id == "a" and suggest(s).reason == "disagreement"
    s.votes["a"] = 1
    assert suggest(s).reason == "margin"
    s.votes.update(b=-1, c=1)
    assert suggest(s) is None


@pytest.mark.parametrize(
    "mode,feedback,rerank",
    [
        ("dense", False, False),
        ("lexical", False, False),
        ("hybrid", False, False),
        ("hybrid", True, False),
        ("hybrid", True, True),
        ("auto", False, False),
    ],
)
def test_rationales_follow_scoring_stages(tmp_path, mode, feedback, rerank):
    settings = Settings(
        workspace=FIXTURE.parent,
        data_dir=tmp_path,
        hybrid=HybridConfig(dense_candidates=2, lexical_candidates=4, rrf_k=13),
    )
    with TestClient(create_app(settings, OfflineEmbedder(), reranker=Reverse())) as client:
        repo = indexed(client)
        data = search(
            client, repo, mode=mode, query="normalize_inputs", feedback=feedback, rerank=rerank
        ).json()
        expected = "neural" if rerank else data.get("route", {}).get("mode", mode)
        assert data["results"] and ("confidence" in data) == feedback
        assert ("suggestion" in data) == feedback
        for hit in data["results"]:
            info = data["rationales"][hit["chunk_id"]]
            assert info["method"] == expected and info["total"] == hit["score"]
            parts = info["contributions"]
            if expected in ("hybrid", "lexical"):
                assert sum(p["value"] for p in parts) == pytest.approx(hit["score"])
            else:
                assert not parts
            if rerank:
                assert info["original_rank"] == data["ranking"]["original_ranks"][hit["chunk_id"]]
