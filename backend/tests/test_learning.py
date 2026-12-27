from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from test_api import FIXTURE
from test_neural import indexed

from app.config import Settings
from app.learning.trainer import fit, split, valid
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder


def test_group_splits():
    train, test = split(list(enumerate(range(30))))
    assert not set(train) & set(test)
    assert len(train) == 24 and len(test) == 6
    assert not valid([0] * 7 + [float("nan")])
    with pytest.raises(ValueError):
        fit([[([0] * 8, 1)]])


def test_vote_train_approve_and_rollback(tmp_path):
    settings = Settings(workspace=FIXTURE.parent, data_dir=tmp_path)

    def start():
        return TestClient(create_app(settings, OfflineEmbedder()))

    with start() as client:
        repo = indexed(client)

        def hybrid(q, adaptive=False):
            response = client.post(
                "/api/search",
                json=dict(repo_id=repo, query=q, mode="hybrid", feedback=True, adaptive=adaptive),
            )
            assert response.status_code == 200
            return response.json()

        for i in range(30):
            result = hybrid(f"normalize inputs sample {i}")
            scope = dict(repo_id=repo, index_version=result["index_version"])
            a, b = result["results"][:2]

            def vote(hit, label):
                return client.post(
                    "/api/feedback",
                    json=dict(
                        **scope, session=result["session"], symbol_id=hit["symbol_id"], label=label
                    ),
                )

            if i == 0:
                assert result["confidence"]["state"] == "collecting"
                suggested = result["suggestion"]["symbol_id"]
                assert suggested in {r["symbol_id"] for r in result["results"]}
                voted = vote(b, 1).json()
                assert voted["order"][0] == b["symbol_id"]
                assert voted["suggestion"]["symbol_id"] != b["symbol_id"]
                assert vote(b, 0).json()["order"][0] == a["symbol_id"]
                assert vote({"symbol_id": "foreign"}, 1).status_code == 409
            vote(b, 1)
            vote(b, 1)
            vote(a, -1)
        deadline = monotonic() + 5
        while monotonic() < deadline:
            status = client.get("/api/rankers", params=scope).json()
            if status["runs"] and status["runs"][0]["state"] != "training":
                break
            sleep(0.02)
        assert status["votes"] == 60 and status["groups"] == 30 and status["active"] is None
        pilot = hybrid("fresh question")
        confidence = pilot["confidence"]
        assert confidence["state"] == "ready"
        assert (
            confidence["groups"] == 30
            and confidence["train"] == 24
            and confidence["validation"] == 6
        )
        assert confidence["brier"] < confidence["baseline"]
        assert pilot["suggestion"]["reason"] == "uncertainty"
        assert pilot["suggestion"]["symbol_id"] == min(
            confidence["estimates"], key=lambda k: abs(confidence["estimates"][k] - 0.5)
        )
        assert hybrid("normalize inputs sample 1")["confidence"]["groups"] == 29
        assert client.get("/api/rankers", params=scope).json()["votes"] == 60
        run = status["runs"][0]
        assert run["state"] == "ready"
        body = dict(**scope, action="activate", expected=None, target=run["id"])
        assert client.post("/api/rankers", json=body).json()["active"] == run["id"]
        assert client.post("/api/rankers", json=body).status_code == 409
        learned = hybrid("normalize inputs sample 1", True)
        assert learned["profile"] == run["id"]
        scores = []
        for hit in learned["results"]:
            info = learned["rationales"][hit["chunk_id"]]
            assert info["method"] == "adaptive"
            assert sum(part["value"] for part in info["contributions"]) == pytest.approx(
                info["total"]
            )
            scores.append(info["total"])
        assert scores == sorted(scores, reverse=True)
        assert "profile" not in hybrid("normalize inputs sample 1")
    with start() as client:
        assert client.get("/api/rankers", params=scope).json()["active"] == run["id"]
        rolled = client.post(
            "/api/rankers", json=dict(**scope, action="rollback", expected=run["id"], target=None)
        )
        assert rolled.json()["active"] is None
        assert vote(a, 0).status_code == 409


def test_failed_candidate_and_corrupt_numeric_artifact(tmp_path):
    from app.learning.store import LearningStore

    store = LearningStore(tmp_path / "learning.sqlite3")
    try:
        failed = store.start("repo", [], None)
        store.finish(failed, "failed", None, None)
        with pytest.raises(ValueError):
            store.change("repo", None, failed, False)
        corrupted = store.start("repo", [], None)
        store.finish(corrupted, "ready", [1], {})
        with pytest.raises(ValueError):
            store.change("repo", None, corrupted, False)
        assert store.profile("repo") == (None, None)
        store.start("repo", [], None)
    finally:
        store.db.close()
    store = LearningStore(tmp_path / "learning.sqlite3")
    try:
        assert store.latest("repo")[1] == "interrupted"
    finally:
        store.db.close()


def test_feedback_storage_failure_does_not_break_search(tmp_path):
    settings = Settings(workspace=FIXTURE.parent, data_dir=tmp_path)
    (tmp_path / "learning.sqlite3").mkdir()
    with TestClient(create_app(settings, OfflineEmbedder())) as client:
        repo = indexed(client)
        assert not client.get("/api/ml/status").json()["learning"]
        request = dict(repo_id=repo, query="forecast", mode="hybrid")
        assert client.post("/api/search", json=request).status_code == 200
        assert client.post("/api/search", json=dict(request, feedback=True)).status_code == 503
