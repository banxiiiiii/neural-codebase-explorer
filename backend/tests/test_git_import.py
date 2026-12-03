import hashlib
import io
import json
import os
import socket
import tarfile
from contextlib import contextmanager
from dataclasses import replace
from threading import Event
from time import monotonic

import pytest
from fastapi.testclient import TestClient
from test_api import wait_for_job

from app.config import Settings
from app.ingestion.diagnostics import ScanCollector, merge_scan_reports
from app.ingestion.file_scanner import ImportProblem, ScanResult, file_exclusion, scan_python_report
from app.ingestion.git_manager import GithubImporter, GitLimits, archive_parts
from app.ingestion.github_url import github_url
from app.ingestion.remote_http import BoundedReader, Deadline, PublicHTTPS, public_address
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder

SHA = "a" * 40
URL = "https://github.com/team/original-fixture"
CODE = "raise RuntimeError('never execute imported code')\ndef normalize_inputs(values): return values\n"


class Response(io.BytesIO):
    def __init__(self, body=b"", status=200, location=""):
        super().__init__(body)
        self.status, self.location = status, location

    def getheader(self, name, default=None):
        return self.location if name == "Location" else default


def archive(entries=None):
    output = io.BytesIO()
    entries = entries if entries is not None else [("model.py", CODE.encode()), ("README.md", b"original")]
    with tarfile.open(fileobj=output, mode="w:gz") as tar:
        root = tarfile.TarInfo("fixture-commit/")
        root.type = tarfile.DIRTYPE
        tar.addfile(root)
        for name, value in entries:
            member = tarfile.TarInfo("fixture-commit/" + name)
            if value is None:
                member.type, member.linkname = tarfile.SYMTYPE, "/outside/must-not-read.py"
                tar.addfile(member)
            else:
                member.size = len(value)
                tar.addfile(member, io.BytesIO(value))
    return output.getvalue()


class Transport:
    def __init__(self, payload=None):
        self.payload = archive() if payload is None else payload
        self.sha = SHA
        self.status = 200
        self.location = None
        self.tree_payload = None
        self.calls = []

    @contextmanager
    def open(self, url, deadline, **kwargs):
        deadline.remaining()
        self.calls.append((url, kwargs))
        if "/commits/" in url:
            yield Response(self.sha.encode(), self.status)
        elif "/tarball/" in url:
            yield Response(status=302, location=self.location or
                           f"https://codeload.github.com/team/original-fixture/legacy.tar.gz/{self.sha}")
        elif "/git/trees/" in url:
            if self.tree_payload is not None:
                yield Response(json.dumps(self.tree_payload).encode())
                return
            entries = []
            with tarfile.open(fileobj=io.BytesIO(self.payload), mode="r:gz") as tar:
                for member in tar:
                    if member.isfile():
                        data = tar.extractfile(member).read()
                        digest = hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
                        entries.append({"path": member.name.split("/", 1)[1], "mode": "100644",
                                        "type": "blob", "sha": digest})
            yield Response(json.dumps({"truncated": False, "tree": entries}).encode())
        else:
            yield Response(self.payload)


@pytest.mark.parametrize("source", [
    "https://GitHub.com/Team/Original-Fixture.git/", URL,
])
def test_github_identity_canonicalization(source):
    assert github_url(source) == URL


@pytest.mark.parametrize("source", [
    "http://github.com/a/b", "git@github.com:a/b", "file:///a/b", "ssh://github.com/a/b",
    "https://github.com.evil/a/b", "https://user:token@github.com/a/b",
    "https://github.com:443/a/b", "https://github.com/a/b?ref=main", "https://github.com/a/b#x",
    "https://127.0.0.1/a/b", "https://gitlab.com/a/b", "https://github.com/a/b/tree/main",
    "https://github.com/a/%2e%2e", "https://github.com/a/..", "https://github.com/a/b\\c",
])
def test_invalid_or_unsupported_git_urls_are_rejected(source):
    with pytest.raises(ImportProblem, match="public HTTPS GitHub"):
        github_url(source)


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.1", "169.254.169.254", "192.168.0.2", "::1", "fc00::1",
    "::ffff:127.0.0.1", "224.0.0.1", "2002:0a00:0001::1",
])
def test_dns_rejects_private_special_and_mixed_answers(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("140.82.112.3", 443)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)),
    ])
    with pytest.raises(ImportProblem, match="non-public"):
        public_address("api.github.com", Deadline(monotonic() + 5))


def test_dns_failure_and_timeout_are_bounded(monkeypatch):
    def unavailable(*args, **kwargs):
        raise OSError("private resolver details")

    monkeypatch.setattr(socket, "getaddrinfo", unavailable)
    with pytest.raises(ImportProblem, match="could not be resolved"):
        public_address("api.github.com", Deadline(monotonic() + 1))
    release = Event()

    def blocked(*args, **kwargs):
        release.wait(2)
        return []

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    try:
        with pytest.raises(ImportProblem, match="DNS lookup timed out"):
            public_address("api.github.com", Deadline(monotonic() + 0.02))
    finally:
        release.set()


def test_bounded_reader_rejects_limit_plus_one_and_expired_deadline():
    reader = BoundedReader(io.BytesIO(b"abcd"), 3, Deadline(monotonic() + 1), "byte limit")
    assert reader.read(2) == b"ab"
    with pytest.raises(ImportProblem, match="byte limit"):
        reader.read(2)
    with pytest.raises(ImportProblem, match="timed out"):
        BoundedReader(io.BytesIO(b""), 2, Deadline(monotonic() - 1), "limit").read()


@pytest.mark.parametrize("url", ["http://api.github.com/a", "https://localhost/a",
                                      "https://api.github.com@127.0.0.1/a"])
def test_transport_rejects_unapproved_destinations_before_connecting(url):
    with pytest.raises(ImportProblem, match="destination"):
        with PublicHTTPS().open(url, Deadline(monotonic() + 1)):
            raise AssertionError("must not connect")


@pytest.mark.parametrize("name", [
    "../escape.py", "/absolute.py", "root/../../escape.py", "root/a\\b.py",
    "root/c:/escape.py", "root/./a.py", "root/a//b.py", "root/NUL.py", "root/trailing./a.py",
])
def test_archive_path_aliases_are_rejected(name):
    with pytest.raises(ImportProblem, match="unsafe"):
        archive_parts(name, None, 32)


def test_materialization_uses_workspace_pins_commit_skips_links_and_cleans_up(tmp_path):
    transport = Transport(archive([("model.py", CODE.encode()), ("escape.py", None)]))
    importer = GithubImporter(transport=transport)
    with importer.prepare(tmp_path, URL) as checkout:
        assert checkout.commit_sha == SHA
        checkout.path.resolve().relative_to(tmp_path.resolve())
        assert (checkout.path / "model.py").read_text() == CODE
        assert not (checkout.path / "escape.py").exists()
        assert checkout.omissions.counts == {"symlink": 1}
    assert list(tmp_path.iterdir()) == []
    assert transport.calls[0][1]["accept"] == "application/vnd.github.sha"
    assert transport.calls[1][0].endswith("/tarball/" + SHA)
    assert transport.calls[1][1]["accept"] == "application/vnd.github+json"
    assert transport.calls[2][0].endswith("/" + SHA)


@pytest.mark.parametrize("location", [
    "http://codeload.github.com/team/original-fixture/legacy.tar.gz/" + SHA,
    "https://127.0.0.1/archive", "https://codeload.github.com/other/repo/tar.gz/" + SHA,
    "https://codeload.github.com/team/original-fixture/tar.gz/main",
])
def test_archive_redirect_cannot_change_destination_repository_or_commit(tmp_path, location):
    transport = Transport()
    transport.location = location
    with pytest.raises(ImportProblem, match="archive destination"):
        with GithubImporter(transport=transport).prepare(tmp_path, URL):
            pass
    assert len(transport.calls) == 2


@pytest.mark.parametrize("status,message", [(404, "not found"), (403, "rate limit"),
                                           (429, "rate limit"), (301, "moved"), (409, "no downloadable")])
def test_remote_errors_are_actionable_without_leaking_response_body(tmp_path, status, message):
    transport = Transport()
    transport.status = status
    with pytest.raises(ImportProblem, match=message):
        with GithubImporter(transport=transport).prepare(tmp_path, URL):
            pass
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("limits,payload,message", [
    (replace(GitLimits(), download_bytes=4), archive(), "download limit"),
    (replace(GitLimits(), unpacked_bytes=1024), archive(), "unpacked limit"),
    (replace(GitLimits(), entries=1), archive(), "entry limit"),
    (replace(GitLimits(), depth=1), archive([("a/b.py", b"x")]), "unsafe"),
    (GitLimits(), archive([("../escape.py", b"x")]), "unsafe"),
    (GitLimits(), archive([("a.py", b"x"), ("a.py", b"y")]), "duplicate"),
    (GitLimits(), b"not gzip", "invalid"),
])
def test_archive_limits_and_invalid_content_fail_with_cleanup(tmp_path, limits, payload, message):
    with pytest.raises(ImportProblem, match=message):
        with GithubImporter(transport=Transport(payload), limits=limits).prepare(tmp_path, URL):
            pass
    assert list(tmp_path.iterdir()) == []
    assert not (tmp_path.parent / "escape.py").exists()


def captured_scanner(workspace, path):
    """Test-only adapter for original regular fixture files, not production protection."""
    path.resolve().relative_to(workspace.resolve())
    files, collector = {}, ScanCollector()
    for file in sorted(path.glob("*")):
        reason = file_exclusion(file.name)
        if reason:
            collector.add(reason, file.name)
        else:
            files[file.name] = file.read_bytes().decode("utf-8")
    return ScanResult(files, collector.report(files, complete=True))


@pytest.mark.parametrize("production", [False, True])
def test_git_http_index_search_source_reimport_failure_and_restart(tmp_path, production):
    if production and os.name not in {"posix", "nt"}:
        pytest.skip("production archive-to-scanner integration requires a supported OS")
    settings = Settings(workspace=tmp_path, data_dir=tmp_path / "data")
    transport = Transport(archive([("model.py", CODE.encode()), ("escape.py", None)]))
    importer = GithubImporter(transport=transport)

    class CountEncoder(OfflineEmbedder):
        calls = 0

        def embed_documents(self, texts):
            self.calls += 1
            return super().embed_documents(texts)

    encoder = CountEncoder()
    scanner = scan_python_report if production else captured_scanner

    def app():
        return create_app(settings, encoder, scanner=scanner, git_importer=importer)

    def imported(client):
        response = client.post("/api/repos", json={"source_type": "public_git", "source": URL + ".git"})
        assert response.status_code == 202, response.text
        ids = response.json()
        return ids, wait_for_job(client, ids["job_id"], {"COMPLETED", "FAILED"})

    with TestClient(app()) as client:
        ids, job = imported(client)
        assert job["status"] == "COMPLETED", job
        repo = client.get("/api/repos").json()[0]
        assert repo["source_type"] == "public_git" and repo["source"] == URL
        assert repo["commit_sha"] == SHA
        first = client.post("/api/search", json={"repo_id": ids["repo_id"], "query": "normalize inputs"}).json()
        assert all(hit["commit_sha"] == SHA for hit in first["results"])
        lexical = client.post("/api/search", json={"repo_id": ids["repo_id"],
                              "query": "normalize_inputs", "mode": "lexical"}).json()
        assert lexical["index_version"] == first["index_version"] and lexical["results"]
        assert all(hit["commit_sha"] == SHA for hit in lexical["results"])
        hybrid = client.post("/api/search", json={"repo_id": ids["repo_id"],
                             "query": "normalize_inputs", "mode": "hybrid"}).json()
        assert hybrid["index_version"] == first["index_version"] and hybrid["results"]
        assert all(hit["commit_sha"] == SHA and 0 < hit["score"] <= 2 / 61 for hit in hybrid["results"])
        report_path = f"/api/repos/{ids['repo_id']}/diagnostics"
        original = client.get(report_path).json()
        assert original["report"]["scanner"]["counts"] == {"symlink": 1}
        assert client.get(f"/api/repos/{ids['repo_id']}/source", params={
            "path": "model.py", "index_version": first["index_version"],
        }).json()["code"] == CODE
        _, job = imported(client)
        assert job["status"] == "COMPLETED" and encoder.calls == 1
        # A new Git commit with unchanged Python still publishes its actual revision.
        transport.sha = "b" * 40
        _, job = imported(client)
        assert job["status"] == "COMPLETED" and encoder.calls == 2
        current = client.get(report_path).json()
        current_lexical = client.post("/api/search", json={"repo_id": ids["repo_id"],
                                      "query": "normalize_inputs", "mode": "lexical"}).json()
        current_hybrid = client.post("/api/search", json={"repo_id": ids["repo_id"],
                                     "query": "normalize_inputs", "mode": "hybrid"}).json()
        assert current["index_version"] != original["index_version"]
        assert client.get(report_path, params={"index_version": first["index_version"]}).status_code == 409
        transport.status = 404
        failed_ids, job = imported(client)
        assert job["status"] == "FAILED" and "not found" in job["error"]
        assert client.get(report_path).json() == current
        assert client.get(f"/api/jobs/{failed_ids['job_id']}/diagnostics").json()["report"] is None
    calls = len(transport.calls)
    with TestClient(app()) as client:
        assert client.get(report_path).json() == current
        restored_lexical = client.post("/api/search", json={"repo_id": ids["repo_id"],
                                       "query": "normalize_inputs", "mode": "lexical"}).json()
        assert restored_lexical["results"] == current_lexical["results"]
        assert restored_lexical["index_version"] == current["index_version"]
        restored_hybrid = client.post("/api/search", json={"repo_id": ids["repo_id"],
                                      "query": "normalize_inputs", "mode": "hybrid"}).json()
        assert restored_hybrid["index_version"] == current["index_version"]
        assert restored_hybrid["results"] == current_hybrid["results"]
        assert client.get("/api/repos").json()[0]["commit_sha"] == "b" * 40
        assert client.get(f"/api/repos/{ids['repo_id']}/source", params={"path": "model.py"}).json()["code"] == CODE
    assert len(transport.calls) == calls and encoder.calls == 2
    assert not list(tmp_path.glob(".nce-git-*"))


def test_report_merge_preserves_caps_counts_and_incomplete_status():
    first, second = ScanCollector(), ScanCollector()
    for number in range(101):
        first.add("symlink", str(number))
        second.add("special_file", str(number))
    combined = merge_scan_reports(first.report({"x.py": "é"}, complete=False),
                                 second.report({}, complete=True))
    assert combined.counts == {"symlink": 101, "special_file": 101}
    assert len(combined.records) == 100 and combined.truncated and not combined.complete
    assert combined.accepted_files == 1 and combined.accepted_bytes == 2


@pytest.mark.parametrize("sha", ["", "z" * 40, "A" * 40, "a" * 200, "é" * 40])
def test_invalid_commit_response_stops_before_archive_download(tmp_path, sha):
    transport = Transport()
    transport.sha = sha
    with pytest.raises(ImportProblem, match="Invalid GitHub commit"):
        with GithubImporter(transport=transport).prepare(tmp_path, URL):
            pass
    assert len(transport.calls) == 1


def test_cloning_progress_and_duplicate_requests_share_one_job(tmp_path):
    entered, release = Event(), Event()

    class BlockingTransport(Transport):
        @contextmanager
        def open(self, *args, **kwargs):
            if not self.calls:
                entered.set()
                assert release.wait(5)
            with super().open(*args, **kwargs) as response:
                yield response

    settings = Settings(workspace=tmp_path, data_dir=tmp_path / "data")
    transport = BlockingTransport()
    with TestClient(create_app(settings, OfflineEmbedder(), scanner=captured_scanner,
                               git_importer=GithubImporter(transport=transport))) as client:
        body = {"source_type": "public_git", "source": URL}
        try:
            ids = client.post("/api/repos", json=body).json()
            assert entered.wait(5)
            assert client.get(f"/api/jobs/{ids['job_id']}").json()["status"] == "CLONING"
            assert client.post("/api/repos", json={**body, "source": URL + ".git/"}).json() == ids
        finally:
            release.set()
        assert wait_for_job(client, ids["job_id"], {"COMPLETED", "FAILED"})["status"] == "COMPLETED"
    assert len(transport.calls) == 4


def test_invalid_public_url_never_enqueues_or_calls_transport(tmp_path):
    transport = Transport()
    with TestClient(create_app(Settings(workspace=tmp_path, data_dir=tmp_path / "data"),
                               OfflineEmbedder(), git_importer=GithubImporter(transport=transport))) as client:
        response = client.post("/api/repos", json={"source_type": "public_git", "source": "https://localhost/x/y"})
        assert response.status_code == 400
        assert client.get("/api/repos").json() == []
    assert transport.calls == []


def test_connection_uses_approved_address_but_original_tls_hostname(monkeypatch):
    from app.ingestion.remote_http import PinnedConnection

    calls = []

    class RawSocket:
        def settimeout(self, timeout):
            assert timeout > 0

    raw = RawSocket()

    def connect(address, timeout):
        calls.append(address)
        return raw

    class TLSContext:
        def wrap_socket(self, sock, *, server_hostname):
            assert sock is raw and server_hostname == "api.github.com"
            calls.append(server_hostname)
            return raw

    monkeypatch.setattr(socket, "create_connection", connect)
    connection = PinnedConnection("api.github.com", "140.82.112.3", Deadline(monotonic() + 2))
    connection._context = TLSContext()
    connection.connect()
    assert calls == [("140.82.112.3", 443), "api.github.com"]


def test_transport_total_deadline_interrupts_stalled_body(monkeypatch):
    from app.ingestion import remote_http

    aborted = Event()

    class Socket:
        def shutdown(self, how):
            aborted.set()

    class SlowResponse(Response):
        def read(self, size=-1):
            assert aborted.wait(2)
            return b""

    class Connection:
        sock = Socket()

        def __init__(self, host, address, deadline):
            assert host == "api.github.com" and address == "140.82.112.3"

        def connect(self):
            pass

        def request(self, method, target, *, headers):
            assert method == "GET" and target == "/test"
            assert "Authorization" not in headers

        def getresponse(self):
            return SlowResponse()

        def close(self):
            pass

    monkeypatch.setattr(remote_http, "public_address", lambda *args: "140.82.112.3")
    monkeypatch.setattr(remote_http, "PinnedConnection", Connection)
    with pytest.raises(ImportProblem, match="timed out"):
        with PublicHTTPS().open("https://api.github.com/test", Deadline(monotonic() + 0.03)) as response:
            response.read()


@pytest.mark.parametrize("payload,message", [
    ({"truncated": True, "tree": []}, "incomplete"),
    ({"truncated": False, "tree": "invalid"}, "invalid"),
    ({"truncated": False, "tree": [{"path": "model.py", "sha": "b" * 40,
                                    "type": "blob", "mode": "100644"}]}, "differs from its Git blobs"),
    ({"truncated": False, "tree": []}, "differs from its Git blobs"),
])
def test_commit_tree_must_be_complete_and_match_captured_python(tmp_path, payload, message):
    transport = Transport()
    transport.tree_payload = payload
    with pytest.raises(ImportProblem, match=message):
        with GithubImporter(transport=transport).prepare(tmp_path, URL):
            pass
    assert list(tmp_path.iterdir()) == []
