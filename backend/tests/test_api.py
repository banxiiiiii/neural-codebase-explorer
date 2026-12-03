import os
from pathlib import Path
from shutil import copytree
from threading import Event
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.ingestion.file_scanner import ImportProblem, scan_python
from app.ingestion.splitting import source_text
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "sample_python_repo"
QUERY = "Where do we normalize inputs before forecasting?"


@pytest.fixture(params=["captured", "production"])
def scanner(request):
    if request.param == "production":
        if os.name not in {"posix", "nt"}:
            pytest.skip("production scanner requires a supported desktop OS")
        return scan_python

    # Test-only adapter for controlled fixture files. It has none of the production
    # scanner's path protections and must never be used by the running application.
    def captured(workspace: Path, repository: Path) -> dict[str, str]:
        repository.relative_to(workspace)
        return {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(repository.glob("*.py"))
        }

    return captured


def import_repo(client: TestClient, source: str) -> dict:
    response = client.post("/api/repos", json={"source": source})
    assert response.status_code == 202, response.text
    return response.json()


def wait_for_job(client: TestClient, job_id: str, target: set[str]) -> dict:
    deadline = monotonic() + 5
    while monotonic() < deadline:
        response = client.get(f"/api/jobs/{job_id}")
        assert response.status_code == 200
        state = response.json()
        if state["status"] in target:
            return state
        sleep(0.01)
    raise AssertionError(f"Job failed to reach {target}: {state}")


def search(client: TestClient, repo_id: str, **overrides):
    return client.post("/api/search", json={"repo_id": repo_id, "query": QUERY, **overrides})


def test_index_search_and_open_the_same_snapshot(tmp_path: Path, scanner):
    repo = copytree(FIXTURE, tmp_path / "forecast")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "other.py").write_text("def unrelated(): return 123\n")

    with TestClient(
        create_app(Settings(workspace=tmp_path, data_dir=tmp_path / "data"),
                   OfflineEmbedder(), scanner=scanner)
    ) as client:
        assert client.get("/api/health").json() == {
            "status": "ok",
            "embedding_model": "offline-feature-hash",
        }
        imported = import_repo(client, "forecast")
        other = import_repo(client, "other")
        for item in (imported, other):
            state = wait_for_job(client, item["job_id"], {"COMPLETED", "FAILED"})
            assert state["status"] == "COMPLETED", state
        repo_id = imported["repo_id"]
        response = search(client, repo_id, top_k=1)
        assert response.status_code == 200
        data = response.json()
        assert data["repo_id"] == repo_id
        [hit] = data["results"]
        assert hit["symbol_name"] == "normalize_inputs"
        assert hit["file_path"] == "forecast.py"
        assert (hit["start_line"], hit["end_line"]) == (1, 5)
        assert search(client, other["repo_id"]).json()["results"][0]["symbol_name"] == "unrelated"

        (repo / "forecast.py").write_text("# changed after indexing\n")
        prefix = f"/api/repos/{repo_id}"
        assert client.get(f"{prefix}/files").json() == ["forecast.py", "report.py"]
        source = client.get(
            f"{prefix}/source",
            params={
                "path": hit["file_path"],
                "index_version": data["index_version"],
            },
        ).json()
        assert hit["commit_sha"] == source["commit_sha"]
        assert hit["code"] == source_text(source["code"].split("\n"), 1, 5)
        assert (
            client.get(f"{prefix}/source", params={"path": "../other/other.py"}).status_code == 404
        )

        reimport = import_repo(client, "forecast")
        assert reimport["repo_id"] == repo_id
        assert (
            wait_for_job(client, reimport["job_id"], {"COMPLETED", "FAILED"})["status"]
            == "COMPLETED"
        )
        assert (
            client.get(
                f"{prefix}/source",
                params={
                    "path": hit["file_path"],
                    "index_version": data["index_version"],
                },
            ).status_code
            == 409
        )


def test_pending_and_failed_jobs_do_not_activate_a_partial_index(tmp_path: Path, scanner):
    copytree(FIXTURE, tmp_path / "forecast")
    started = Event()
    release = Event()

    class ControlledEmbedder(OfflineEmbedder):
        fail = False

        def embed_documents(self, texts):
            if self.fail:
                return [[float("nan")]] * len(texts)
            started.set()
            if not release.wait(timeout=5):
                raise RuntimeError("Test did not release embedding")
            return super().embed_documents(texts)

    embedder = ControlledEmbedder()
    settings = Settings(workspace=tmp_path, data_dir=tmp_path / "data")
    with TestClient(create_app(settings, embedder, scanner=scanner)) as client:
        imported = import_repo(client, "forecast")
        repo_id = imported["repo_id"]
        try:
            assert started.wait(timeout=5)
            assert import_repo(client, "forecast") == imported
            assert search(client, repo_id).status_code == 409
        finally:
            release.set()
        assert (
            wait_for_job(client, imported["job_id"], {"COMPLETED", "FAILED"})["status"]
            == "COMPLETED"
        )
        active = search(client, repo_id).json()["index_version"]

        embedder.fail = True
        (tmp_path / "forecast" / "new.py").write_text("def new(): return 42\n")
        retry = import_repo(client, "forecast")
        failed = wait_for_job(client, retry["job_id"], {"COMPLETED", "FAILED"})
        assert failed["status"] == "FAILED"
        assert failed["error"]
        assert search(client, repo_id).json()["index_version"] == active


def test_request_validation_and_supported_modes(tmp_path: Path):
    with TestClient(create_app(Settings(workspace=tmp_path, data_dir=tmp_path / "data"))) as client:
        assert search(client, "missing").status_code == 404
        assert search(client, "missing", query=" ").status_code == 422
        assert search(client, "missing", top_k=51).status_code == 422
        assert search(client, "missing", mode="hybrid").status_code == 404
        assert search(client, "missing", rerank=True).status_code == 400
        assert client.get("/api/jobs/missing").status_code == 404
        assert client.post("/api/repos", json={"source": "../"}).status_code == 400
        assert client.post("/api/repos", json={"source": " "}).status_code == 422
        assert (
            client.post(
                "/api/repos",
                json={
                    "source_type": "public_git",
                    "source": "https://example.com/repo",
                },
            ).status_code
            == 400
        )


def test_empty_repository_can_be_indexed_and_searched(tmp_path: Path, scanner):
    (tmp_path / "empty").mkdir()

    class NoEncodingExpected(OfflineEmbedder):
        def embed_documents(self, texts):
            raise AssertionError("An empty repository must not need document encoding")

        def embed_query(self, text):
            raise AssertionError("An empty index must not need query encoding")

    with TestClient(
        create_app(Settings(workspace=tmp_path, data_dir=tmp_path / "data"),
                   NoEncodingExpected(), scanner=scanner)
    ) as client:
        imported = import_repo(client, "empty")
        state = wait_for_job(client, imported["job_id"], {"COMPLETED", "FAILED"})
        assert state["status"] == "COMPLETED", state
        for mode in ("dense", "lexical", "hybrid"):
            assert search(client, imported["repo_id"], mode=mode).json()["results"] == []
        assert client.get(f"/api/repos/{imported['repo_id']}/files").json() == []


def test_scan_failure_reports_reason_without_activating_index(tmp_path: Path):
    (tmp_path / "unreadable").mkdir()

    def unavailable(workspace, repository):
        raise ImportProblem("The repository could not be read.")

    settings = Settings(workspace=tmp_path, data_dir=tmp_path / "data")
    with TestClient(create_app(settings, scanner=unavailable)) as client:
        imported = import_repo(client, "unreadable")
        state = wait_for_job(client, imported["job_id"], {"COMPLETED", "FAILED"})
        assert state["status"] == "FAILED"
        assert state["error"] == "The repository could not be read."
        assert search(client, imported["repo_id"]).status_code == 409


def test_query_encoder_failure_keeps_the_active_index(tmp_path: Path, scanner):
    copytree(FIXTURE, tmp_path / "forecast")

    class FailingQueryEmbedder(OfflineEmbedder):
        fail = False

        def embed_query(self, text):
            if self.fail:
                raise RuntimeError("private backend failure detail")
            return super().embed_query(text)

    embedder = FailingQueryEmbedder()
    settings = Settings(workspace=tmp_path, data_dir=tmp_path / "data")
    with TestClient(create_app(settings, embedder, scanner=scanner)) as client:
        imported = import_repo(client, "forecast")
        state = wait_for_job(client, imported["job_id"], {"COMPLETED", "FAILED"})
        assert state["status"] == "COMPLETED", state
        previous = search(client, imported["repo_id"]).json()
        embedder.fail = True
        failed = search(client, imported["repo_id"])
        assert failed.status_code == 503
        assert failed.json() == {"detail": "The embedding backend could not process the query."}
        embedder.fail = False
        recovered = search(client, imported["repo_id"]).json()
        assert recovered["index_version"] == previous["index_version"]
        assert recovered["results"] == previous["results"]
