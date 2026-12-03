"""Application journeys and resource boundaries; production scanning also runs on POSIX CI."""

import asyncio
import json
import os
import sqlite3
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_api import wait_for_job
from test_persistence import index

from app.config import Settings
from app.ingestion.diagnostics import ScanCollector
from app.ingestion.file_scanner import ImportProblem, ScanResult, scan_python_report
from app.ingestion.splitting import source_text
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.request_limits import MAX_REQUEST_BYTES, RequestBodyLimit


@pytest.mark.parametrize(
    "production",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                os.name not in {"posix", "nt"}, reason="production scanner requires a supported OS"
            ),
        ),
    ],
)
def test_complete_journey_reindex_failures_concurrent_search_and_restart(tmp_path, production):
    workspace = tmp_path / "workspace"
    (workspace / "repo").mkdir(parents=True)
    (workspace / "other").mkdir()
    marker = tmp_path / "must-not-execute"
    original = (
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('executed')\n\n"
        "def normalize_inputs(values):\n    return values\n"
    )
    sources = {
        "repo": {"fixture.py": original},
        "other": {"foreign.py": "def foreign_symbol(): return 123\n"},
    }
    settings = Settings(workspace=workspace, data_dir=tmp_path / "data")
    entered, release = Event(), Event()
    block = fail = False

    def write_sources():
        for repo, files in sources.items():
            for path, code in files.items():
                (workspace / repo / path).write_text(code, encoding="utf-8")

    def scanner(root, repo):
        if block:
            entered.set()
            assert release.wait(5)
        if fail:
            collector = ScanCollector()
            collector.add("source_limit", ".")
            raise ImportProblem(
                "Controlled source limit.", report=collector.report({}, complete=False)
            )
        return (
            scan_python_report(root, repo)
            if production
            else ScanResult(
                sources[repo.name].copy(), ScanCollector().report(sources[repo.name], complete=True)
            )
        )

    def search(client, repo_id, mode):
        response = client.post(
            "/api/search", json={"repo_id": repo_id, "query": "normalize_inputs", "mode": mode}
        )
        assert response.status_code == 200, response.text
        result = response.json()
        for hit in result["results"]:
            preview = client.get(
                f"/api/repos/{repo_id}/source",
                params={
                    "path": hit["file_path"],
                    "index_version": result["index_version"],
                },
            )
            assert preview.status_code == 200
            assert preview.json()["commit_sha"] == hit["commit_sha"]
            assert hit["code"] == source_text(
                preview.json()["code"].split("\n"), hit["start_line"], hit["end_line"]
            )
        return result

    write_sources()
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        other = client.post("/api/repos", json={"source": "other"}).json()
        assert (
            wait_for_job(client, other["job_id"], {"COMPLETED", "FAILED"})["status"] == "COMPLETED"
        )
        previous = {
            mode: search(client, ids["repo_id"], mode) for mode in ("dense", "lexical", "hybrid")
        }
        assert all(value["results"] for value in previous.values())
        assert not marker.exists()
        assert client.get("/api/explanations").json()["enabled"] is False
        assert (
            client.post(
                "/api/ask", json={"repo_id": ids["repo_id"], "question": "normalize"}
            ).status_code
            == 503
        )
        unchanged, job = index(client)
        assert job["status"] == "COMPLETED" and unchanged["repo_id"] == ids["repo_id"]
        assert (
            search(client, ids["repo_id"], "hybrid")["index_version"]
            == previous["hybrid"]["index_version"]
        )
        for mode in previous:
            assert all(
                hit["file_path"] == "foreign.py"
                for hit in search(client, other["repo_id"], mode)["results"]
            )
        for path in (
            "../other/foreign.py",
            "/etc/passwd",
            "fixture.py/../foreign.py",
            "fixture.py%00",
        ):
            assert (
                client.get(f"/api/repos/{ids['repo_id']}/source", params={"path": path}).status_code
                == 404
            )

        sources["repo"]["fixture.py"] = original + "\ndef new_symbol(): return 42\n"
        write_sources()
        block = fail = True
        try:
            pending = client.post("/api/repos", json={"source": "repo"}).json()
            assert entered.wait(5)
            assert client.post("/api/repos", json={"source": "repo"}).json() == pending
            for mode in previous:
                current = search(client, ids["repo_id"], mode)
                assert current["results"] == previous[mode]["results"]
                assert current["index_version"] == previous[mode]["index_version"]
        finally:
            release.set()
        assert (
            wait_for_job(client, pending["job_id"], {"COMPLETED", "FAILED"})["status"] == "FAILED"
        )
        details = client.get(f"/api/jobs/{pending['job_id']}/diagnostics").json()
        assert details["report"]["scanner"]["complete"] is False
        assert (
            search(client, ids["repo_id"], "hybrid")["index_version"]
            == previous["hybrid"]["index_version"]
        )
        block = fail = False
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        current = {mode: search(client, ids["repo_id"], mode) for mode in previous}
        version = current["hybrid"]["index_version"]
        assert version != previous["hybrid"]["index_version"]
        for endpoint in ("source", "diagnostics"):
            assert (
                client.get(
                    f"/api/repos/{ids['repo_id']}/{endpoint}",
                    params={
                        "path": "fixture.py",
                        "index_version": previous["hybrid"]["index_version"],
                    },
                ).status_code
                == 409
            )

    class NoDocumentEncoding(OfflineEmbedder):
        def embed_documents(self, texts):
            raise AssertionError("Restart must not embed documents")

    def no_scan(*args):
        raise AssertionError("Restart must not read the worktree")

    (workspace / "repo" / "fixture.py").unlink()
    with TestClient(create_app(settings, NoDocumentEncoding(), scanner=no_scan)) as client:
        for mode in current:
            restored = search(client, ids["repo_id"], mode)
            assert restored["results"] == current[mode]["results"]
            assert restored["index_version"] == version
        assert client.get(f"/api/jobs/{pending['job_id']}").json()["status"] == "FAILED"
    assert not marker.exists()


@pytest.mark.parametrize("corruption", ["code", "range", "hash", "file", "duplicate", "path"])
def test_restart_rejects_inconsistent_captured_source_before_serving(capture, corruption):
    settings, _, _, scanner = capture
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
    with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
        payload = json.loads(db.execute("SELECT payload FROM chunks").fetchone()[0])
        if corruption == "code":
            payload["code"] = "invented source"
        elif corruption == "range":
            payload["end_line"] = 100
        elif corruption == "hash":
            payload["content_hash"] = "invalid"
        elif corruption == "file":
            db.execute("UPDATE files SET code='changed captured source'")
        elif corruption == "duplicate":
            db.execute("INSERT INTO chunks SELECT repo_id,version,ordinal+1,payload FROM chunks")
        elif corruption == "path":
            payload["file_path"] = "../foreign.py"
            db.execute("UPDATE files SET path='../foreign.py'")
        db.execute("UPDATE chunks SET payload=? WHERE ordinal=0", (json.dumps(payload),))
    with pytest.raises(ValueError, match="Snapshot|snapshot"):
        with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)):
            pass


def test_chunk_and_repository_limits_leave_completed_snapshot_available(capture, monkeypatch):
    import app.workers.indexing_worker as worker

    settings, files, _, scanner = capture
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        ids, _ = index(client)
        original = client.get("/api/repos").json()[0]["active_index_version"]
        files["fixture.py"] += "\ndef extra_symbol(): return 1\n"
        monkeypatch.setattr(worker, "MAX_CHUNKS", 1)
        _, failed = index(client)
        assert failed["status"] == "FAILED" and "too many" in failed["error"]
        assert client.get("/api/repos").json()[0]["active_index_version"] == original
        monkeypatch.setattr(worker, "MAX_REPOSITORIES", 1)
        (settings.workspace / "other").mkdir()
        assert client.post("/api/repos", json={"source": "other"}).status_code == 409
        assert len(client.get("/api/repos").json()) == 1


@pytest.mark.parametrize("path", ["repos", "search", "ask"])
def test_oversized_json_is_rejected_before_provider_or_ingestion(capture, path):
    settings, _, _, scanner = capture
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        response = client.post(
            f"/api/{path}",
            content=b" " * (MAX_REQUEST_BYTES + 1),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 413
        assert client.get("/api/repos").json() == []
        exact = b'{"repo_id":"missing","query":"test"}'
        response = client.post(
            "/api/search",
            content=exact + b" " * (MAX_REQUEST_BYTES - len(exact)),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 404  # The inclusive byte limit reaches the route.


@pytest.mark.parametrize(
    "lengths,expected",
    [
        ([], 413),
        ([(b"content-length", b"1")], 413),
        ([(b"content-length", b"-1")], 400),
        ([(b"content-length", b"1"), (b"content-length", b"2")], 400),
    ],
)
def test_streamed_body_limit_counts_actual_bytes_even_with_missing_or_false_length(
    lengths, expected
):
    sent = []
    messages = iter(
        [
            {"type": "http.request", "body": b"x" * MAX_REQUEST_BYTES, "more_body": True},
            {"type": "http.request", "body": b"x", "more_body": False},
        ]
    )

    async def downstream(*args):
        raise AssertionError("Oversized body must not reach the application")

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    asyncio.run(
        RequestBodyLimit(downstream)(
            {"type": "http", "method": "POST", "path": "/api/search", "headers": lengths},
            receive,
            send,
        )
    )
    assert sent[0]["status"] == expected
