import os
import subprocess
import sys
from pathlib import Path
from runpy import run_path
from shutil import copytree
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from test_neural import indexed

from app import demo
from app.config import PROJECT_ROOT, Settings
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder


def test_cached_cuda_probe(tmp_path, monkeypatch):
    configure = run_path(str(PROJECT_ROOT / "dev.py"))["configure_cached_ml"]
    (tmp_path / ".local/models/models--jinaai--jina-code-embeddings-0.5b").mkdir(parents=True)
    cuda = tmp_path / ".local/cuda-runtime"
    (cuda / "torch").mkdir(parents=True)
    (cuda / "torch/__init__.py").touch()
    env = {"PYTHONPATH": "original"}
    python = Path(sys.executable)
    calls = []

    def probe(command, **kwargs):
        calls.append(kwargs["env"]["PYTHONPATH"])
        return subprocess.CompletedProcess(command, int(len(calls) == 1), stderr=b"[WinError 4551]")

    monkeypatch.setattr(subprocess, "run", probe)
    configure(python, env, tmp_path)
    assert env["PYTHONPATH"] == "original" and env["HF_HUB_OFFLINE"] == "1"
    assert env["NCE_EMBEDDING_BACKEND"] == "jina"
    env["NCE_DEVICE"] = "cpu"
    configure(python, env, tmp_path)
    assert len(calls) == 1
    env["NCE_DEVICE"] = "auto"
    configure(python, env, tmp_path)
    expected = str(cuda) + os.pathsep + "original"
    assert calls == [expected, expected] and env["PYTHONPATH"] == expected


def test_isolated_demo(tmp_path, monkeypatch):
    workspace = copytree(PROJECT_ROOT / "demo" / "workspace", tmp_path / "demo" / "workspace")
    directory = run_path(str(PROJECT_ROOT / "dev.py"))["demo_directory"]
    data = directory(tmp_path)
    validate = demo.validate
    monkeypatch.setattr(demo, "validate", lambda s: validate(s, tmp_path))
    normal = Settings(workspace=PROJECT_ROOT / "fixtures", data_dir=tmp_path / "normal")
    settings = Settings(workspace=workspace, data_dir=data, demo=True)
    with TestClient(create_app(normal, OfflineEmbedder())) as regular:
        main_repo = indexed(regular)
        before = regular.get("/api/repos").json()
        assert regular.post("/api/demo/replay", json={}).status_code == 404
        assert regular.get("/api/repos", headers={"X-NCE-Mode": "demo"}).status_code == 409
        with TestClient(create_app(settings, OfflineEmbedder())) as client:
            assert client.get("/api/repos").status_code == 409
            client.headers.update({"X-NCE-Mode": "demo"})
            assert client.post("/api/repos", json={"source": "other"}).status_code == 400
            repo = indexed(client)
            scope = dict(
                repo_id=repo,
                index_version=client.get("/api/repos").json()[0]["active_index_version"],
            )
            replay = client.post("/api/demo/replay", json=scope)
            assert replay.json()["submitted"] == 30
            prediction = client.post(
                "/api/search",
                json=dict(
                    repo_id=repo, query="Where are features centered?", mode="hybrid", feedback=True
                ),
            ).json()
            assert prediction["confidence"]["simulated"]
            assert prediction["confidence"]["groups"] == 30
            assert prediction["suggestion"]["symbol_id"] in {
                row["symbol_id"] for row in prediction["results"]
            }
            assert client.get("/api/evaluation").json()["status"] == "PROVISIONAL_DRAFT_LABELS"
            trial_request = dict(**scope, query="Where are features centered?")
            tuned = client.post("/api/adapter", json=trial_request)
            assert tuned.status_code == 200, tuned.text
            trial = tuned.json()
            assert trial["simulated"] and trial["training"] == 24 and trial["validation"] == 6
            assert trial["results"] and 0 <= trial["after"] <= 1
            original = client.post(
                "/api/search", json=dict(repo_id=repo, query=trial_request["query"])
            ).json()
            assert original["results"] == trial["baseline"]
            assert client.post("/api/adapter", json=trial_request).json() == trial
            query = "Where do we normalize inputs before forecasting?"
            expanded = client.post("/api/expand", json=dict(**scope, query=query)).json()
            assert "normalize_inputs" in expanded["terms"]
            seed = next(r for r in expanded["results"] if r["symbol_name"] == "normalize_inputs")
            body = dict(**scope, symbol_id=seed["symbol_id"])
            graph = client.post("/api/graph/learned", json=body).json()
            impact = client.post("/api/impact", json=body).json()
            assert graph["metrics"]["validation"] == 6
            assert impact["results"][0]["path"][0]["source"]["symbol_name"] == "prepare_features"
            print(
                "Stage B offline demo",
                graph["metrics"],
                expanded["terms"],
                "adapter",
                trial["before"],
                trial["after"],
            )
            deadline = monotonic() + 5
            while monotonic() < deadline:
                status = client.get("/api/rankers", params=scope).json()
                if status["runs"] and status["runs"][0]["state"] != "training":
                    break
                sleep(0.02)
            assert status["active"] is None
            candidate = status["runs"][0]
            assert candidate["state"] == "ready", candidate
            switch = dict(**scope, expected=None, target=candidate["id"], action="activate")
            assert client.post("/api/rankers", json=switch).json()["active"] == candidate["id"]
            switch.update(expected=candidate["id"], target=None, action="rollback")
            assert client.post("/api/rankers", json=switch).json()["active"] is None
        fresh = directory(tmp_path, True)
        assert data != fresh and directory(tmp_path) == fresh
        with TestClient(
            create_app(Settings(workspace=workspace, data_dir=fresh, demo=True), OfflineEmbedder()),
            headers={"X-NCE-Mode": "demo"},
        ) as reset:
            assert reset.get("/api/repos").json() == []
        assert regular.get("/api/repos").json() == before
        state = regular.get(
            "/api/rankers",
            params=dict(repo_id=main_repo, index_version=before[0]["active_index_version"]),
        )
        assert state.json()["votes"] == 0 and state.json()["active"] is None
        with pytest.raises(ValueError):
            validate(Settings(workspace=workspace, data_dir=normal.data_dir, demo=True), tmp_path)
        with pytest.raises(ValueError):
            validate(Settings(workspace=workspace, data_dir=data), tmp_path)
