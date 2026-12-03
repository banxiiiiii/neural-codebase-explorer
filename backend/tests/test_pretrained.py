import math
import os
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.ingestion.chunker import chunk_python
from app.main import create_app
from app.ml.embedding_service import JinaEmbedder
from app.retrieval.dense import DenseIndex

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "sample_python_repo"
pytestmark = [
    pytest.mark.pretrained,
    pytest.mark.skipif(os.getenv("NCE_TEST_PRETRAINED") != "1", reason="requires opt-in model download"),
]


@pytest.fixture(scope="module")
def model():
    return JinaEmbedder()


def test_jina_can_embed_fixture_and_rank_query(model):
    chunks = [
        chunk
        for path in sorted(FIXTURE.glob("*.py"))
        for chunk in chunk_python(
            path.read_text(),
            file_path=path.name,
            repo_id="demo",
            index_version="test",
            commit_sha="snapshot:demo",
        )
    ]
    vectors = model.embed_documents([chunk.embedding_text for chunk in chunks])
    assert all(len(row) == 896 and all(math.isfinite(value) for value in row) for row in vectors)
    assert all(math.isclose(math.hypot(*row), 1.0, abs_tol=1e-5) for row in vectors)
    single = model.embed_documents([chunks[0].embedding_text])[0]
    assert sum(a * b for a, b in zip(single, vectors[0], strict=True)) > 0.9999
    assert model._model.tokenizer.padding_side == "left"
    assert model._model.max_seq_length == 2048
    assert model._model[1].pooling_mode_lasttoken is True
    assert str(model._model[0].auto_model.dtype) == "torch.float32"
    assert model._model[0].auto_model.config._attn_implementation == "sdpa"
    tokens = model._model.tokenize(["word " * 4000])
    assert tokens["input_ids"].shape[1] == 2048
    index = DenseIndex.build(chunks, vectors, model.config.dimension)
    vector = model.embed_query("Where do we normalize inputs before forecasting?")
    assert len(vector) == 896 and all(math.isfinite(value) for value in vector)
    assert "normalize_inputs" in {hit.symbol_name for hit in index.search(vector, 3)}


def test_jina_search_and_source_through_api(model, tmp_path, monkeypatch):
    (tmp_path / "fixture").mkdir()
    captured = {path.name: path.read_text(encoding="utf-8") for path in FIXTURE.glob("*.py")}
    # Controlled captured source isolates real model/API integration from POSIX scanning.
    with TestClient(create_app(
        Settings(workspace=tmp_path, data_dir=tmp_path / "data"), model,
        scanner=lambda workspace, repository: captured.copy()
    )) as client:
        imported = client.post("/api/repos", json={"source": "fixture"})
        assert imported.status_code == 202
        ids = imported.json()
        deadline = monotonic() + 30
        while monotonic() < deadline:
            job = client.get(f"/api/jobs/{ids['job_id']}").json()
            if job["status"] in {"COMPLETED", "FAILED"}:
                break
            sleep(0.02)
        assert job["status"] == "COMPLETED", job
        response = client.post("/api/search", json={
            "repo_id": ids["repo_id"],
            "query": "Which routine rescales observations using the training statistics?",
            "top_k": 1,
        })
        assert response.status_code == 200
        result = response.json()
        [hit] = result["results"]
        assert hit["symbol_name"] == "normalize_inputs"
        assert (hit["start_line"], hit["end_line"]) == (1, 5)
        source = client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": hit["file_path"], "index_version": result["index_version"],
        })
        assert source.status_code == 200
        assert hit["code"] == "\n".join(source.json()["code"].split("\n")[:5])
        hybrid_request = {
            "repo_id": ids["repo_id"], "query": "Where do we normalize inputs before forecasting?",
            "mode": "hybrid", "top_k": 3,
        }
        hybrid_response = client.post("/api/search", json=hybrid_request)
        assert hybrid_response.status_code == 200
        hybrid = hybrid_response.json()
        assert hybrid["index_version"] == result["index_version"]
        assert "normalize_inputs" in {item["symbol_name"] for item in hybrid["results"]}
        assert all(0 < item["score"] <= 2 / 61 for item in hybrid["results"])
        for item in hybrid["results"]:
            preview = client.get(f"/api/repos/{ids['repo_id']}/source", params={
                "path": item["file_path"], "index_version": hybrid["index_version"],
            }).json()
            assert item["code"] == "\n".join(preview["code"].split("\n")[item["start_line"] - 1:item["end_line"]])

    def no_documents(texts):
        raise AssertionError("Restart must load the saved Jina vectors")

    def no_scan(workspace, repository):
        raise AssertionError("Restart must load captured source")

    monkeypatch.setattr(model, "embed_documents", no_documents)
    with TestClient(create_app(
        Settings(workspace=tmp_path, data_dir=tmp_path / "data"), model, scanner=no_scan
    )) as client:
        restored = client.post("/api/search", json={
            "repo_id": ids["repo_id"],
            "query": "Which routine rescales observations using the training statistics?",
            "top_k": 1,
        })
        assert restored.status_code == 200
        assert restored.json()["index_version"] == result["index_version"]
        assert restored.json()["results"] == result["results"]
        restored_hybrid = client.post("/api/search", json=hybrid_request)
        assert restored_hybrid.status_code == 200
        assert restored_hybrid.json()["index_version"] == hybrid["index_version"]
        assert restored_hybrid.json()["results"] == hybrid["results"]
