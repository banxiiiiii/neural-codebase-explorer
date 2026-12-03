import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from time import monotonic, sleep
from uuid import NAMESPACE_URL, uuid5

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.ingestion.chunker import CHUNKING_VERSION, chunk_python
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.retrieval.dense import DenseIndex
from app.schemas.repository import IndexJob, JobStatus, Repository
from app.storage.models import Snapshot
from app.storage.store import SnapshotStore
from app.storage.vectors import QdrantVectors

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "sample_python_repo"
QUERY = "Where do we normalize inputs before forecasting?"


@pytest.fixture
def setup(tmp_path):
    workspace = tmp_path / "workspace"
    (workspace / "repo").mkdir(parents=True)
    settings = Settings(workspace=workspace, data_dir=tmp_path / "data")
    source = {path.name: path.read_text(encoding="utf-8") for path in FIXTURE.glob("*.py")}
    # Controlled source capture only; production scanner integration is tested separately.
    return settings, source


def application(settings, source, embedder=None):
    return create_app(settings, embedder or OfflineEmbedder(),
                      scanner=lambda workspace, repository: source.copy())


def index(client):
    response = client.post("/api/repos", json={"source": "repo"})
    assert response.status_code == 202, response.text
    ids = response.json()
    deadline = monotonic() + 10
    while monotonic() < deadline:
        state = client.get(f"/api/jobs/{ids['job_id']}").json()
        if state["status"] in {"COMPLETED", "FAILED"}:
            return ids, state
        sleep(0.01)
    raise AssertionError("Indexing did not finish")


def query(client, repo_id):
    return client.post("/api/search", json={"repo_id": repo_id, "query": QUERY})


def snapshot(repo_id, version):
    code = "def normalize_inputs(values):\n    return values\n"
    chunks = tuple(chunk_python(code, file_path="fixture.py", repo_id=repo_id,
                                index_version=version, commit_sha="snapshot:" + version))
    encoder = OfflineEmbedder()
    dense = DenseIndex.build(list(chunks), encoder.embed_documents(
        [chunk.embedding_text for chunk in chunks]
    ), encoder.config.dimension)
    return Snapshot(version, "snapshot:" + version, {"fixture.py": code}, dense,
                    encoder.config, CHUNKING_VERSION)


def publish(store, repo_id, version):
    item = snapshot(repo_id, version)
    repo = Repository(repo_id=repo_id, source_type="local", display_name=repo_id, source=repo_id)
    job = IndexJob(job_id=repo_id + version, repo_id=repo_id, status=JobStatus.QUEUED)
    store.metadata.enqueue(repo, job, 32)
    store.stage(repo_id, item)
    repo = repo.model_copy(update={"active_index_version": version, "commit_sha": item.commit_sha})
    store.metadata.activate(repo, item, job.model_copy(
        update={"status": JobStatus.COMPLETED, "progress": 1}
    ))
    return item


def test_restart_restores_search_source_jobs_without_scanning_or_reembedding(setup):
    settings, source = setup
    with TestClient(application(settings, source)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED", job
        previous = query(client, ids["repo_id"]).json()
        repos = client.get("/api/repos").json()
    source.clear()  # The original worktree is no longer needed to open captured source.

    class NoDocuments(OfflineEmbedder):
        def embed_documents(self, texts):
            raise AssertionError("Restart must restore vectors without re-embedding")

    def no_scan(workspace, repository):
        raise AssertionError("Restart must not read the worktree")

    with TestClient(create_app(settings, NoDocuments(), scanner=no_scan)) as client:
        assert client.get("/api/repos").json() == repos
        assert client.get(f"/api/jobs/{ids['job_id']}").json() == job
        restored = query(client, ids["repo_id"]).json()
        assert restored["index_version"] == previous["index_version"]
        assert restored["results"] == previous["results"]
        hit = restored["results"][0]
        response = client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": hit["file_path"], "index_version": restored["index_version"],
        })
        assert response.status_code == 200
        assert hit["code"] == "\n".join(response.json()["code"].split("\n")[:5])
        assert hit["commit_sha"] == response.json()["commit_sha"]


def test_unchanged_import_reuses_the_published_vectors_even_after_restart(setup):
    settings, source = setup

    class CountEncoding(OfflineEmbedder):
        calls = 0

        def embed_documents(self, texts):
            self.calls += 1
            return super().embed_documents(texts)

    encoder = CountEncoding()
    with TestClient(application(settings, source, encoder)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        first = query(client, ids["repo_id"]).json()
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        assert encoder.calls == 1
        assert query(client, ids["repo_id"]).json()["results"] == first["results"]
    with TestClient(application(settings, source, encoder)) as client:
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        assert encoder.calls == 1


def test_rejected_enqueue_is_a_safe_503_and_leaves_no_repository(setup):
    settings, source = setup
    with TestClient(application(settings, source)) as client:
        with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
            db.executescript("""
                CREATE TRIGGER reject_job BEFORE INSERT ON jobs
                BEGIN SELECT RAISE(ABORT, 'internal storage failure'); END;
            """)
        response = client.post("/api/repos", json={"source": "repo"})
        assert response.status_code == 503
        assert response.json() == {"detail": "Storage could not accept this indexing job."}
        assert client.get("/api/repos").json() == []


def test_cleanup_failure_keeps_success_and_is_retried_on_restart(setup, monkeypatch):
    settings, source = setup
    original = SnapshotStore.cleanup

    def unavailable(self):
        if self.metadata.references():
            raise OSError("cleanup temporarily unavailable")
        return original(self)

    monkeypatch.setattr(SnapshotStore, "cleanup", unavailable)
    with TestClient(application(settings, source)) as client:
        ids, first_job = index(client)
        assert first_job["status"] == "COMPLETED"
        source["new.py"] = "def new_symbol(): return 42\n"
        _, second_job = index(client)
        assert second_job["status"] == "COMPLETED"
        active = query(client, ids["repo_id"]).json()["index_version"]
    monkeypatch.setattr(SnapshotStore, "cleanup", original)
    with TestClient(application(settings, {})) as client:
        assert query(client, ids["repo_id"]).json()["index_version"] == active
    store = SnapshotStore(settings.data_dir, settings.workspace)
    try:
        assert len(store.vectors.collections()) == 1
    finally:
        store.close()


def test_startup_cleanup_failure_still_validates_and_serves_active_data(setup, monkeypatch):
    settings, source = setup
    with TestClient(application(settings, source)) as client:
        ids, state = index(client)
        assert state["status"] == "COMPLETED"
        original = query(client, ids["repo_id"]).json()

    def unavailable(self, versions):
        raise OSError("temporary garbage collection failure")

    monkeypatch.setattr(QdrantVectors, "retain", unavailable)
    with TestClient(application(settings, {})) as client:
        assert query(client, ids["repo_id"]).json()["results"] == original["results"]


def test_sqlite_publication_failure_rolls_back_candidate_and_survives_restart(setup):
    settings, source = setup
    with TestClient(application(settings, source)) as client:
        ids, state = index(client)
        assert state["status"] == "COMPLETED"
        previous = query(client, ids["repo_id"]).json()
        # Force a real transaction failure after candidate files/chunks are inserted.
        with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
            db.executescript("""
                CREATE TRIGGER reject_publication BEFORE UPDATE OF active_version ON repositories
                BEGIN SELECT RAISE(ABORT, 'injected publication failure'); END;
            """)
        source["new.py"] = "def candidate(): return 42\n"
        failed_ids, failed = index(client)
        assert failed["status"] == "FAILED"
        assert query(client, ids["repo_id"]).json()["results"] == previous["results"]
    with TestClient(application(settings, {})) as client:
        assert query(client, ids["repo_id"]).json()["index_version"] == previous["index_version"]
        assert client.get(f"/api/jobs/{failed_ids['job_id']}").json()["status"] == "FAILED"
    with sqlite3.connect(settings.data_dir / "metadata.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM files WHERE path='new.py'").fetchone()[0] == 0
    store = SnapshotStore(settings.data_dir, settings.workspace)
    try:
        assert len(store.vectors.collections()) == 1
    finally:
        store.close()


@pytest.mark.parametrize("crash_point", ["queued", "staged", "corrupt", "committed"])
def test_abrupt_process_exit_recovers_only_complete_publications(setup, crash_point):
    settings, source = setup
    with TestClient(application(settings, source)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = query(client, ids["repo_id"]).json()["index_version"]
    # A fresh process exits without closing Qdrant/SQLite or running finally blocks.
    child = r'''
import os, sys
from pathlib import Path
from app.ingestion.chunker import CHUNKING_VERSION, chunk_python
from app.ml.embedding_service import OfflineEmbedder
from app.retrieval.dense import DenseIndex
from app.schemas.repository import IndexJob, JobStatus
from app.storage.models import Snapshot
from app.storage.store import SnapshotStore
from app.storage.vectors import QdrantVectors
from qdrant_client.local.qdrant_local import META_INFO_FILENAME
store = SnapshotStore(Path(sys.argv[1]), Path(sys.argv[2]))
repo = store.metadata.repositories()[0]
job = IndexJob(job_id="crash-job", repo_id=repo.repo_id, status=JobStatus.INDEXING, progress=0.9)
store.metadata.enqueue(repo, job, 32)
if sys.argv[3] == "queued":
    os._exit(17)
code = "def after_restart():\n    return 'forecast normalized inputs'\n"
encoder = OfflineEmbedder()
chunks = list(chunk_python(code, file_path="candidate.py", repo_id=repo.repo_id,
    index_version="candidate", commit_sha="snapshot:candidate"))
dense = DenseIndex.build(chunks, encoder.embed_documents([c.embedding_text for c in chunks]), 256)
item = Snapshot("candidate", "snapshot:candidate", {"candidate.py":code}, dense,
    encoder.config, CHUNKING_VERSION)
store.stage(repo.repo_id, item)
if sys.argv[3] == "corrupt":
    # Simulate interruption halfway through the candidate's Qdrant JSON catalog write.
    catalog = Path(sys.argv[1]) / "vectors" / QdrantVectors.collection(repo.repo_id, "candidate")
    (catalog / META_INFO_FILENAME).write_text('{"collections":', encoding="utf-8")
if sys.argv[3] == "committed":
    updated = repo.model_copy(update={"active_index_version":"candidate",
        "commit_sha":"snapshot:candidate"})
    store.metadata.activate(updated, item, job.model_copy(
        update={"status":JobStatus.COMPLETED,"progress":1}))
os._exit(17)
'''
    result = subprocess.run(
        [sys.executable, "-c", child, str(settings.data_dir), str(settings.workspace), crash_point],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 17, result.stderr
    with TestClient(application(settings, {})) as client:
        job = client.get("/api/jobs/crash-job").json()
        restored = query(client, ids["repo_id"]).json()
        if crash_point == "committed":
            assert job["status"] == "COMPLETED"
            assert restored["index_version"] == "candidate"
            assert restored["results"][0]["file_path"] == "candidate.py"
        else:
            assert job["status"] == "FAILED"
            assert "interrupted" in job["error"]
            assert restored["index_version"] == original
    store = SnapshotStore(settings.data_dir, settings.workspace)
    try:
        assert len(store.vectors.collections()) == 1
    finally:
        store.close()


def test_model_change_requires_reindex_but_keeps_source_readable(setup):
    settings, source = setup
    with TestClient(application(settings, source)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        original = query(client, ids["repo_id"]).json()
    encoder = OfflineEmbedder()
    encoder.config = replace(encoder.config, revision="changed")
    with TestClient(application(settings, source, encoder)) as client:
        response = query(client, ids["repo_id"])
        assert response.status_code == 409
        assert "Reindex" in response.json()["detail"]
        assert client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": "forecast.py", "index_version": original["index_version"],
        }).status_code == 200
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        assert query(client, ids["repo_id"]).json()["index_version"] != original["index_version"]


def test_store_preserves_repository_isolation_and_prunes_obsolete_versions(tmp_path):
    store = SnapshotStore(tmp_path / "data", tmp_path)
    try:
        first = publish(store, "first", "v1")
        publish(store, "second", "v1")
        publish(store, "first", "v2")
        store.cleanup()
        assert store.metadata.references() == {("first", "v2"), ("second", "v1")}
        assert not store.metadata.has_version("first", "v1")
        assert store.load("second", "v1").dense.chunks[0].repo_id == "second"
        assert len(store.vectors.collections()) == 2
        assert store.load("first", "v2").files == first.files
        # Same-version staging is idempotent and never rewrites an active collection.
        store.stage("first", snapshot("first", "v2"))
    finally:
        store.close()


def test_vector_payload_filter_rejects_foreign_repository(tmp_path):
    store = SnapshotStore(tmp_path / "data", tmp_path)
    try:
        item = publish(store, "first", "v1")
        with store.vectors._open(store.vectors.collection("first", "v1")) as client:
            client.set_payload(
                "chunks", payload={"repo_id": "foreign"},
                points=[str(uuid5(NAMESPACE_URL, item.dense.chunks[0].chunk_id))],
            )
        with pytest.raises(ValueError, match="repository/version"):
            store.load("first", "v1")
    finally:
        store.close()


def test_vector_write_failure_never_creates_a_published_version(tmp_path):
    class FailingVectors(QdrantVectors):
        def write(self, *args, **kwargs):
            super().write(*args, **kwargs)
            raise OSError("injected vector persistence failure")

    workspace = tmp_path / "workspace"
    (workspace / "repo").mkdir(parents=True)
    vectors = FailingVectors(tmp_path / "data" / "vectors")
    store = SnapshotStore(tmp_path / "data", workspace, vectors=vectors)
    from app.workers.indexing_worker import IndexingWorker

    worker = IndexingWorker(workspace, OfflineEmbedder(), store=store,
                            scanner=lambda root, repo: {"file.py": "def helper(): return 1\n"})
    try:
        imported = worker.enqueue("repo")
        deadline = monotonic() + 5
        while worker.job(imported.job_id).status not in {JobStatus.COMPLETED, JobStatus.FAILED}:
            assert monotonic() < deadline
            sleep(0.01)
        assert worker.job(imported.job_id).status == JobStatus.FAILED
        assert worker.snapshot(imported.repo_id) is None
        # close waits for failed candidate cleanup before checking durable state.
        worker.close()
        assert not store.metadata.references()
        assert not store.vectors.collections()
    finally:
        worker.close()
        store.close()


def test_workspace_ownership_and_single_process_lock(tmp_path):
    directory = tmp_path / "data"
    store = SnapshotStore(directory, tmp_path)
    try:
        with pytest.raises(RuntimeError, match="already accessed"):
            SnapshotStore(directory, tmp_path)
    finally:
        store.close()
    with pytest.raises(ValueError, match="different workspace"):
        SnapshotStore(directory, tmp_path / "other")
    # Failed startup released the Qdrant lock.
    SnapshotStore(directory, tmp_path).close()


def test_persistent_job_history_is_bounded_and_interrupted_states_recover(tmp_path):
    store = SnapshotStore(tmp_path / "data", tmp_path)
    repo = Repository(repo_id="r", source_type="local", source="repo", display_name="repo")
    try:
        for number in range(40):
            job = IndexJob(job_id=str(number), repo_id="r", status=JobStatus.COMPLETED, progress=1)
            store.metadata.enqueue(repo, job, 32)
        assert len(store.metadata.jobs()) == 32
        assert store.metadata.jobs()[0].job_id == "8"
        pending = [state for state in JobStatus if state not in {JobStatus.COMPLETED, JobStatus.FAILED}]
        for state in pending:
            store.metadata.enqueue(repo, IndexJob(job_id=state.value, repo_id="r", status=state), 32)
        store.recover()
        jobs = {job.job_id: job for job in store.metadata.jobs()}
        assert len(jobs) == 32
        assert all(jobs[state.value].status == JobStatus.FAILED for state in pending)
    finally:
        store.close()


def test_missing_active_vectors_fail_startup_instead_of_serving_partial_index(setup):
    settings, source = setup
    with TestClient(application(settings, source)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        active = query(client, ids["repo_id"]).json()["index_version"]
    store = SnapshotStore(settings.data_dir, settings.workspace)
    store.vectors.discard(ids["repo_id"], active)
    store.close()
    with pytest.raises(ValueError, match="not found"):
        with TestClient(application(settings, {})):
            pass


def test_environment_settings_select_persistent_storage(monkeypatch, tmp_path):
    monkeypatch.setenv("NCE_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("NCE_DATA_DIR", str(tmp_path / "durable"))
    settings = Settings.from_env()
    assert settings.workspace == tmp_path
    assert settings.data_dir == tmp_path / "durable"
    monkeypatch.delenv("NCE_DATA_DIR")
    from app.config import PROJECT_ROOT
    assert Settings.from_env().data_dir == PROJECT_ROOT / ".local" / "data"


def test_empty_completed_index_survives_restart(setup):
    settings, _ = setup
    for _ in range(2):
        with TestClient(application(settings, {})) as client:
            if not client.get("/api/repos").json():
                ids, job = index(client)
                assert job["status"] == "COMPLETED"
            repo_id = client.get("/api/repos").json()[0]["repo_id"]
            assert query(client, repo_id).json()["results"] == []


def test_restored_vectors_reject_invalid_data():
    item = snapshot("r", "v")
    for rows in ([[float("nan")] * 256], [[1.0] * 255], [[0.2] * 256]):
        with pytest.raises(ValueError):
            DenseIndex.restore(item.dense.chunks, rows, 256)


@pytest.mark.parametrize("kind,source,name,end,legacy_version", [
    ("class", {"catalog.py": 'class OrbitCatalog:\n    """Satellite trajectories."""\n'},
     "OrbitCatalog", 2, "python-definitions-v1"),
    ("module", {"settings.py": "FORECAST_SCALE = 2\nFORECAST_MEAN = 0\n"},
     "<module>:1", 2, "python-definitions-v2-classes"),
])
def test_new_chunk_kinds_reindex_legacy_snapshot_and_survive_restart(
    setup, monkeypatch, kind, source, name, end, legacy_version,
):
    from app.workers import indexing_worker

    settings, _ = setup
    filename = next(iter(source))
    current_chunker = indexing_worker.chunk_python

    def legacy_chunker(*args, **kwargs):
        return (item for item in current_chunker(*args, **kwargs) if item.chunk_type != kind)

    with monkeypatch.context() as legacy:
        legacy.setattr(indexing_worker, "CHUNKING_VERSION", legacy_version)
        legacy.setattr(indexing_worker, "chunk_python", legacy_chunker)
        with TestClient(application(settings, source)) as client:
            ids, job = index(client)
            assert job["status"] == "COMPLETED"
            old = query(client, ids["repo_id"]).json()
            assert old["results"] == []

    with TestClient(application(settings, source)) as client:
        assert query(client, ids["repo_id"]).json()["index_version"] == old["index_version"]
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        current = query(client, ids["repo_id"]).json()
        assert current["index_version"] != old["index_version"]
        [hit] = current["results"]
        assert hit["symbol_name"] == name
        assert (hit["start_line"], hit["end_line"]) == (1, end)
        preview = client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": filename, "index_version": current["index_version"],
        })
        assert preview.status_code == 200
        assert hit["code"] == preview.json()["code"].removesuffix("\n")
        assert client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": filename, "index_version": old["index_version"],
        }).status_code == 409

    with TestClient(application(settings, {})) as client:
        assert query(client, ids["repo_id"]).json()["results"] == current["results"]


def test_long_symbol_reindex_preserves_identity_and_fragment_sources_after_restart(setup, monkeypatch):
    from app.ingestion import chunker
    from app.ingestion.splitting import MAX_CHUNK_LINES
    from app.workers import indexing_worker

    settings, _ = setup
    code = "def normalize_inputs():\n" + "".join(
        f"    value_{i} = {i}\n" for i in range(MAX_CHUNK_LINES + 4)
    )
    source = {"large.py": code}
    with monkeypatch.context() as legacy:
        legacy.setattr(indexing_worker, "CHUNKING_VERSION", "python-definitions-v3-modules")
        legacy.setattr(chunker, "split_source_range", lambda lines, start, end: [(start, end)])
        with TestClient(application(settings, source)) as client:
            ids, job = index(client)
            assert job["status"] == "COMPLETED"
            old = query(client, ids["repo_id"]).json()
            assert len(old["results"]) == 1
    with TestClient(application(settings, source)) as client:
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        current = query(client, ids["repo_id"]).json()
        assert current["index_version"] != old["index_version"]
        assert len(current["results"]) == 1  # Best fragment represents the logical symbol.
        assert {hit["symbol_id"] for hit in current["results"]} == {old["results"][0]["symbol_id"]}
        for hit in current["results"]:
            preview = client.get(f"/api/repos/{ids['repo_id']}/source", params={
                "path": "large.py", "index_version": current["index_version"],
            })
            assert preview.status_code == 200
            lines = preview.json()["code"].split("\n")
            assert hit["code"] == "\n".join(lines[hit["start_line"] - 1:hit["end_line"]])
    store = SnapshotStore(settings.data_dir, settings.workspace)
    try:
        assert len(store.load(ids["repo_id"], current["index_version"]).dense.chunks) == 2
    finally:
        store.close()
    with TestClient(application(settings, {})) as client:
        assert query(client, ids["repo_id"]).json()["results"] == current["results"]


def test_embedding_context_upgrade_reindexes_without_changing_captured_source(setup, monkeypatch):
    from app.ingestion import chunker
    from app.workers import indexing_worker

    settings, _ = setup
    source = {"context.py": "import statistics\ndef normalize_inputs(values): return values\n"}

    def legacy_context(**values):
        return f"File: {values['file_path']}\nSymbol: {values['symbol_name']}\nLanguage: python"

    with monkeypatch.context() as legacy:
        legacy.setattr(indexing_worker, "CHUNKING_VERSION", "python-definitions-v4-split")
        legacy.setattr(chunker, "build_context", legacy_context)
        with TestClient(application(settings, source)) as client:
            ids, job = index(client)
            assert job["status"] == "COMPLETED"
            old = query(client, ids["repo_id"]).json()
    with TestClient(application(settings, source)) as client:
        _, job = index(client)
        assert job["status"] == "COMPLETED"
        current = query(client, ids["repo_id"]).json()
        assert current["index_version"] != old["index_version"]
        assert {hit["symbol_id"] for hit in current["results"]} == {
            hit["symbol_id"] for hit in old["results"]
        }
        preview = client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": "context.py", "index_version": current["index_version"],
        })
        assert preview.json()["code"] == source["context.py"]
    store = SnapshotStore(settings.data_dir, settings.workspace)
    try:
        restored = store.load(ids["repo_id"], current["index_version"])
        function = next(item for item in restored.dense.chunks if item.chunk_type == "function")
        assert "Signature: def normalize_inputs(values):" in function.embedding_text
        assert "Imports: import statistics" in function.embedding_text
        assert function.code == "def normalize_inputs(values): return values"
    finally:
        store.close()
    with TestClient(application(settings, {})) as client:
        assert query(client, ids["repo_id"]).json()["results"] == current["results"]


def test_parser_warning_summary_does_not_fail_valid_index_or_log_source(setup, caplog):
    settings, _ = setup
    source = {"partial.py": (
        "def invalid():\n    NEVER_LOG_THIS_SOURCE = ?\n"
        "def normalize_inputs(values):\n    return values\n"
    )}
    with TestClient(application(settings, source)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED"
        assert job["error"] is None
        response = query(client, ids["repo_id"])
        assert response.status_code == 200
        assert response.json()["results"][0]["symbol_name"] == "normalize_inputs"
    assert "Parser diagnostics for job" in caplog.text
    assert '"definition_omitted": 1' in caplog.text
    assert '"syntax_error": 1' in caplog.text
    assert "NEVER_LOG_THIS_SOURCE" not in caplog.text
