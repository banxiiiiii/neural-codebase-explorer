"""Combined phase-4 acceptance through HTTP with controlled source capture."""

from fastapi.testclient import TestClient
from test_persistence import index
from test_reporting import attempt_report, snapshot_report

from app.ingestion.chunker import CHUNKING_VERSION
from app.ingestion.splitting import MAX_CHUNK_BYTES, MAX_CHUNK_LINES
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder
from app.storage.store import SnapshotStore


def test_mixed_python_snapshot_reports_grouped_search_exact_source_and_reindex(capture):
    settings, files, collector, scanner = capture
    # Imports and top-level calls are data. Executing this fixture would fail.
    code = (
        "import nonexistent_import_must_never_run\n"
        "raise RuntimeError('must never execute')\n\n"
        "class Forecast:\n"
        "    def normalize_inputs(self, values):\n"
        + "".join(f"        value_{i} = {i}\n" for i in range(MAX_CHUNK_LINES + 6))
        + "        return values\n\n"
        "def oversized():\n"
        "    huge = '" + "x" * (MAX_CHUNK_BYTES + 1) + "'\n"
        "    return 42\n\n"
        "def invalid():\n    value = ?\n"
        "def independent(): return True\n"
    ).replace("\n", "\r\n")
    files.clear()
    files["mixed.py"] = code
    collector.add("generated_file", "schema_pb2.py")
    encoder = OfflineEmbedder()
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED", job
        original = snapshot_report(client, ids["repo_id"])
        assert original["report"]["scanner"]["counts"] == {"generated_file": 1}
        counts = original["report"]["parser"]["counts"]
        assert counts["line_omitted"] == 1 and counts["definition_omitted"] == 1
        response = client.post("/api/search", json={
            "repo_id": ids["repo_id"], "query": "normalize inputs forecast", "top_k": 50,
        })
        assert response.status_code == 200
        search = response.json()
        assert search["index_version"] == original["index_version"]
        hits = search["results"]
        assert len(hits) == len({hit["symbol_id"] for hit in hits})
        assert {hit["symbol_name"] for hit in hits} == {
            "<module>:1", "Forecast", "Forecast.normalize_inputs", "oversized", "independent",
        }
        for hit in hits:
            preview = client.get(f"/api/repos/{ids['repo_id']}/source", params={
                "path": hit["file_path"], "index_version": search["index_version"],
            }).json()
            assert preview["code"] == code
            assert hit["code"] == "\n".join(
                preview["code"].split("\n")[hit["start_line"] - 1:hit["end_line"]]
            ).removesuffix("\r")
            assert hit["commit_sha"] == preview["commit_sha"]
        assert client.get(f"/api/repos/{ids['repo_id']}/source",
                          params={"path": "schema_pb2.py"}).status_code == 404
        # Replace source and findings together. An old version can never fetch new details.
        files["mixed.py"] = "def independent(): return False\n"
        newer_ids, job = index(client)
        assert job["status"] == "COMPLETED"
        current = snapshot_report(client, ids["repo_id"])
        assert current["index_version"] != original["index_version"]
        assert current["report"]["parser"]["counts"] == {}
        assert attempt_report(client, newer_ids)["report"] == current["report"]
        for endpoint in ("diagnostics", "source?path=mixed.py"):
            separator = "&" if "?" in endpoint else "?"
            assert client.get(f"/api/repos/{ids['repo_id']}/{endpoint}{separator}index_version="
                              + original["index_version"]).status_code == 409
    store = SnapshotStore(settings.data_dir, settings.workspace)
    try:
        saved = store.load(ids["repo_id"], current["index_version"])
        assert saved.chunking_version == CHUNKING_VERSION == "python-definitions-v7-reports"
        assert saved.diagnostics.model_dump(mode="json") == current["report"]
        assert not store.metadata.has_version(ids["repo_id"], original["index_version"])
        assert store.metadata.version_diagnostics(ids["repo_id"], original["index_version"]) is None
    finally:
        store.close()
    files.clear()
    with TestClient(create_app(settings, encoder, scanner=scanner)) as client:
        assert snapshot_report(client, ids["repo_id"]) == current
        assert attempt_report(client, ids)["report"] == original["report"]
        assert client.get(f"/api/repos/{ids['repo_id']}/source",
                          params={"path": "mixed.py"}).json()["code"] == "def independent(): return False\n"
