"""Reports use controlled capture, real SQLite/Qdrant, and no imported execution."""

import sqlite3
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_persistence import index

from app.ingestion.diagnostics import DiagnosticCollector
from app.ingestion.file_scanner import ImportProblem
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.schemas.diagnostics import IndexDiagnostics
from app.schemas.repository import IndexJob, JobStatus
from app.storage.sqlite import SqliteMetadata
from app.storage.store import SnapshotStore


def snapshot_report(client, repo_id, version=None):
    response = client.get(f"/api/repos/{repo_id}/diagnostics", params=(
        {"index_version": version} if version else {}
    ))
    assert response.status_code == 200, response.text
    return response.json()


def attempt_report(client, ids):
    response = client.get(f"/api/jobs/{ids['job_id']}/diagnostics")
    assert response.status_code == 200, response.text
    return response.json()


def test_success_cache_and_restart_keep_snapshot_and_attempt_reports_separate(capture):
    settings, files, collector, scanner = capture
    collector.add("hidden_entry", ".git")
    files["broken.py"] = "def invalid():\n    NEVER_COPY_LITERAL = ?\n"

    class CountEncoding(OfflineEmbedder):
        calls = 0

        def embed_documents(self, texts):
            self.calls += 1
            return super().embed_documents(texts)

    encoder = CountEncoding()
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED" and job["error"] is None
        original = snapshot_report(client, ids["repo_id"])
        report = original["report"]
        assert report["scanner"]["accepted_files"] == 2
        assert report["scanner"]["counts"] == {"hidden_entry": 1}
        assert report["parser"]["counts"]["definition_omitted"] == 1
        assert "NEVER_COPY_LITERAL" not in str(report)
        assert attempt_report(client, ids)["report"] == report
        collector.add("generated_file", "schema_pb2.py")
        cached_ids, job = index(client)
        assert job["status"] == "COMPLETED" and encoder.calls == 1
        cached = attempt_report(client, cached_ids)
        assert cached["index_version"] == original["index_version"]
        assert cached["report"]["scanner"]["counts"]["generated_file"] == 1
        assert cached["report"]["parser"] == report["parser"]
        assert snapshot_report(client, ids["repo_id"]) == original

    def no_scan(*args):
        raise AssertionError("Restart must restore reports without reading source")

    files.clear()
    with TestClient(create_app(settings, encoder, scanner=no_scan)) as client:
        assert snapshot_report(client, ids["repo_id"]) == original
        assert attempt_report(client, cached_ids) == cached
        assert encoder.calls == 1


@pytest.mark.parametrize("failure", ["embedding", "publication", "chunk_limit"])
def test_failed_candidate_retains_attempt_but_never_replaces_snapshot_report(capture, monkeypatch, failure):
    from app.workers import indexing_worker

    settings, files, _, scanner = capture

    class FallibleEncoder(OfflineEmbedder):
        fail = False

        def embed_documents(self, texts):
            if self.fail:
                raise RuntimeError("controlled failure")
            return super().embed_documents(texts)

    encoder = FallibleEncoder()
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = snapshot_report(client, ids["repo_id"])
        files["broken.py"] = "def invalid():\n    value = ?\n"
        files["candidate.py"] = "def candidate(): return 42\n"
        if failure == "embedding":
            encoder.fail = True
        elif failure == "chunk_limit":
            monkeypatch.setattr(indexing_worker, "MAX_CHUNKS", 0)
        else:
            with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
                db.executescript("""
                    CREATE TRIGGER reject_report BEFORE INSERT ON version_diagnostics
                    BEGIN SELECT RAISE(ABORT, 'controlled publication failure'); END;
                """)
        failed_ids, job = index(client)
        assert job["status"] == "FAILED"
        failed = attempt_report(client, failed_ids)
        assert failed["job_status"] == "FAILED"
        assert failed["index_version"] != original["index_version"]
        assert failed["report"]["parser"]["counts"]["definition_omitted"] == 1
        assert snapshot_report(client, ids["repo_id"]) == original
        assert client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": "candidate.py", "index_version": original["index_version"],
        }).status_code == 404
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        assert snapshot_report(client, ids["repo_id"]) == original
        assert attempt_report(client, failed_ids) == failed
    with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM version_diagnostics").fetchone()[0] == 1


def test_partial_scan_failure_and_no_completed_snapshot(capture):
    settings, files, collector, _ = capture
    collector.add("source_limit", "too_many.py")

    def fail(*args):
        raise ImportProblem("Source limit reached.", report=collector.report(files, complete=False))

    with TestClient(create_app(settings, OfflineEmbedder(), scanner=fail)) as client:
        ids, job = index(client)
        assert job["status"] == "FAILED"
        failed = attempt_report(client, ids)
        assert failed["index_version"] is None
        assert failed["report"]["parser"] is None
        assert not failed["report"]["scanner"]["complete"]
        assert failed["report"]["scanner"]["counts"] == {"source_limit": 1}
        assert client.get(f"/api/repos/{ids['repo_id']}/diagnostics").status_code == 409
        assert client.get("/api/repos/unknown/diagnostics").status_code == 404
        assert client.get("/api/jobs/unknown/diagnostics").status_code == 404


def test_report_caps_survive_publication_and_restoration(capture):
    settings, files, collector, scanner = capture
    for number in range(105):
        collector.add("unsupported_language", f"ignored-{number}.txt")
        files[f"bad-{number:03}.py"] = "def invalid():\n    value = ?\n"
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        saved = snapshot_report(client, ids["repo_id"])
        for stage in ("scanner", "parser"):
            report = saved["report"][stage]
            assert len(report["records"]) == 100 and report["truncated"]
            assert sum(report["counts"].values()) > 100
        assert saved["report"]["scanner"]["counts"] == {"unsupported_language": 105}
        assert saved["report"]["parser"]["counts"]["definition_omitted"] == 105
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        assert snapshot_report(client, ids["repo_id"]) == saved


def test_readers_keep_completed_report_while_reindex_is_scanning(capture):
    settings, files, collector, scanner = capture
    entered, release = Event(), Event()
    block = False

    def controlled(*args):
        if block:
            entered.set()
            assert release.wait(10)
        return scanner(*args)

    with TestClient(create_app(settings, OfflineEmbedder(), scanner=controlled)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = snapshot_report(client, ids["repo_id"])
        block = True
        files["new.py"] = "def independent(): return True\n"
        collector.add("generated_file", "schema_pb2.py")
        try:
            pending = client.post("/api/repos", json={"source": "repo"}).json()
            assert entered.wait(5)
            assert snapshot_report(client, ids["repo_id"], original["index_version"]) == original
            assert attempt_report(client, pending)["report"] is None
            search = client.post("/api/search", json={"repo_id": ids["repo_id"], "query": "inputs"})
            assert search.json()["index_version"] == original["index_version"]
        finally:
            release.set()
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        current = snapshot_report(client, ids["repo_id"])
        assert current["index_version"] != original["index_version"]
        assert current["report"]["scanner"]["counts"] == {"generated_file": 1}
        assert attempt_report(client, pending)["job_status"] == "COMPLETED"


def test_running_job_reports_unavailability_and_rejects_stale_snapshot_version(capture):
    settings, _, _, scanner = capture
    entered, release = Event(), Event()

    def blocking(*args):
        entered.set()
        assert release.wait(10)
        return scanner(*args)

    with TestClient(create_app(settings, OfflineEmbedder(), scanner=blocking)) as client:
        try:
            ids = client.post("/api/repos", json={"source": "repo"}).json()
            assert entered.wait(5)
            pending = attempt_report(client, ids)
            assert pending["job_status"] == "SCANNING"
            assert pending["report"] is None and pending["index_version"] is None
            assert client.get(f"/api/repos/{ids['repo_id']}/diagnostics").status_code == 409
        finally:
            release.set()
        # Duplicate import waits for or reuses the same captured snapshot.
        completed, job = index(client)
        assert job["status"] == "COMPLETED"
        assert client.get(f"/api/repos/{completed['repo_id']}/diagnostics",
                          params={"index_version": "stale"}).status_code == 409


def test_version_one_migration_preserves_legacy_data_without_fabricating_reports(capture, monkeypatch):
    from app.workers import indexing_worker

    settings, _, _, scanner = capture
    with monkeypatch.context() as legacy:
        legacy.setattr(indexing_worker, "CHUNKING_VERSION", "python-definitions-v6-diagnostics")
        with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
            ids, job = index(client)
            assert job["status"] == "COMPLETED"
            original = snapshot_report(client, ids["repo_id"])
    # Reproduce the v1 layout: the additive report tables did not exist.
    with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
        db.executescript("""
            DROP TABLE version_diagnostics;
            DROP TABLE job_diagnostics;
            PRAGMA user_version=1;
        """)
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        legacy = snapshot_report(client, ids["repo_id"])
        assert legacy["index_version"] == original["index_version"] and legacy["report"] is None
        assert attempt_report(client, ids)["report"] is None
        assert client.get(f"/api/repos/{ids['repo_id']}/source",
                          params={"path": "fixture.py"}).status_code == 200
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        upgraded = snapshot_report(client, ids["repo_id"])
        assert upgraded["index_version"] != legacy["index_version"]
        assert upgraded["report"]["parser"]["counts"] == {}
    with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2


def test_report_recovery_and_retention_follow_job_and_version_lifetimes(capture):
    settings, _, _, scanner = capture
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = snapshot_report(client, ids["repo_id"])
    store = SnapshotStore(settings.data_dir, settings.workspace)
    try:
        repo = store.metadata.repositories()[0]
        partial = IndexDiagnostics(parser=DiagnosticCollector().report())
        for number in range(3):
            pending = IndexJob(job_id=f"pending-{number}", repo_id=repo.repo_id,
                               status=JobStatus.PARSING)
            store.metadata.enqueue(repo, pending, 32)
            store.metadata.save_job_diagnostics(pending.job_id, "candidate", partial)
        store.recover()
        assert store.metadata.jobs()[-1].status == JobStatus.FAILED
        assert store.metadata.job_diagnostics("pending-2") == ("candidate", partial)
        store.metadata.enqueue(repo, IndexJob(job_id="latest", repo_id=repo.repo_id,
                                             status=JobStatus.QUEUED), 1)
        assert store.metadata.job_diagnostics("pending-2") is None
        assert store.metadata.job_diagnostics(ids["job_id"]) is None
        assert store.metadata.version_diagnostics(repo.repo_id, original["index_version"]) is not None
        # Version reports cascade with the obsolete version; job reports do not pin it.
        with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
            db.execute("UPDATE repositories SET active_version=NULL")
        store.metadata.prune_inactive()
        assert store.metadata.version_diagnostics(repo.repo_id, original["index_version"]) is None
    finally:
        store.close()


def test_unknown_metadata_schema_is_rejected_without_modifying_version(capture):
    settings, *_ = capture
    settings.data_dir.mkdir()
    path = settings.data_dir / "metadata.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError, match="Unsupported metadata schema"):
        SqliteMetadata(path, settings.workspace)
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 999
