import pytest
from fastapi.testclient import TestClient
from test_api import FIXTURE, search
from test_neural import indexed

from app.config import Settings
from app.main import create_app
from app.ml import intent
from app.ml.embedding_service import OfflineEmbedder


@pytest.mark.parametrize(
    "query,expected",
    [
        ("normalize_inputs", "exact_symbol"),
        ("test_cache_hits", "exact_symbol"),
        ("How does data normalization work?", "semantic"),
        ("Where is this function tested?", "test_discovery"),
        ("Which class handles authentication?", "class_discovery"),
        ("Find implementations similar to this function", "similarity"),
    ],
)
def test_packaged_intent_predictions(query, expected):
    prediction = intent.classify(query)
    assert prediction.label == expected
    assert 0.45 <= prediction.score <= 1
    assert intent.classify(query) == prediction


def test_no_evidence_or_tied_scores_abstain():
    assert intent.classify("???").model_dump() == {"label": "uncertain"}
    assert intent.classify("normalization of inputs").label == "uncertain"
    model = intent.IntentModel(
        version=1,
        labels=list(intent.Intent),
        intercept=[3, 3, 0, 0, 0],
        terms={"example": [1, 0, 0, 0, 0, 0]},
    )
    assert model.predict("example").label == "uncertain"
    assert model.predict("unseen words").label == "uncertain"


def test_intent_is_advisory_in_every_mode(tmp_path, monkeypatch):
    settings = Settings(workspace=FIXTURE.parent, data_dir=tmp_path)
    with TestClient(create_app(settings, OfflineEmbedder())) as client:
        repo = indexed(client)
        for mode in ("lexical", "dense", "hybrid"):
            response = search(client, repo, mode=mode).json()
            assert response["intent"]["label"] == "semantic"
            with monkeypatch.context() as patch:
                patch.setattr(intent, "load_model", lambda: None)
                baseline = search(client, repo, mode=mode).json()
            assert "intent" not in baseline
            assert response["results"] == baseline["results"]
            assert response["index_version"] == baseline["index_version"]
        assisted = search(client, repo, mode="hybrid", feedback=True).json()
        assert assisted["session"] and assisted["intent"] == response["intent"]
        empty = search(client, repo, query="???", mode="lexical").json()
        assert empty["intent"] == {"label": "uncertain"} and not empty["results"]


@pytest.mark.parametrize("content", [None, b"invalid", b'{"version":1,"terms":{}}'])
def test_missing_or_invalid_model_disables_intent(tmp_path, monkeypatch, content):
    path = tmp_path / "model.json"
    if content is not None:
        path.write_bytes(content)
    monkeypatch.setattr(intent, "MODEL", path)
    intent.load_model.cache_clear()
    try:
        assert intent.classify("query") is None
    finally:
        intent.load_model.cache_clear()
