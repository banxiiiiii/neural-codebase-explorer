import pytest
from fastapi.testclient import TestClient
from test_api import FIXTURE, search
from test_neural import indexed

from app.config import Settings
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.ml.intent import classify
from app.ml.router import route


@pytest.mark.parametrize(
    "query,expected",
    [
        ("normalize_inputs", "lexical"),
        ("Which class handles the forecast?", "hybrid"),
        ("How does data normalization work?", "dense"),
    ],
)
def test_auto_matches_selected_manual_search(tmp_path, query, expected):
    with TestClient(
        create_app(Settings(workspace=FIXTURE.parent, data_dir=tmp_path), OfflineEmbedder())
    ) as client:
        repo = indexed(client)
        auto = search(client, repo, query=query, mode="auto").json()
        manual = search(client, repo, query=query, mode=expected).json()
        assert auto["route"]["mode"] == expected
        assert auto["route"]["reason"] and "route" not in manual
        assert auto["results"] == manual["results"]
        assert auto["index_version"] == manual["index_version"]


def test_auto_handles_encoder_failure_and_rejects_hybrid_only_options(tmp_path):
    class BrokenQuery(OfflineEmbedder):
        def embed_query(self, text):
            raise RuntimeError("unavailable")

    with TestClient(
        create_app(Settings(workspace=FIXTURE.parent, data_dir=tmp_path), BrokenQuery())
    ) as client:
        repo = indexed(client)
        data = search(client, repo, query="tests for forecast", mode="auto").json()
        assert data["route"]["mode"] == "lexical" and data["results"]
        assert "unavailable" in data["route"]["reason"]
        for flag in ("rerank", "adaptive", "feedback"):
            assert search(client, repo, mode="auto", **{flag: True}).status_code == 400


def test_missing_intent_and_incompatible_snapshot():
    assert route("abc", None, {"abc"}, True).mode == "hybrid"
    assert route("abc", classify("abc"), {}, False).mode == "lexical"
    assert route("abc", classify("abc"), {}, True).mode == "dense"
