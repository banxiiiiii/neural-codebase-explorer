from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_api import wait_for_job

from app import native_picker
from app.config import Settings
from app.main import create_app
from app.ml.embedding_service import OfflineEmbedder

ORIGIN = "http://127.0.0.1:5173"
HEADERS = {"origin": ORIGIN, "x-nce-picker": "1"}
PICK = "/api/imports/pick"


@pytest.fixture
def desktop(tmp_path):
    workspace = tmp_path / "workspace"
    (workspace / "project").mkdir(parents=True)
    config = Settings(workspace=workspace, data_dir=tmp_path / "data")
    with TestClient(create_app(config, OfflineEmbedder()), base_url=ORIGIN,
                    client=("127.0.0.1", 51234)) as client:
        yield workspace, client


def test_choose_folder_cancel_and_recover(desktop, monkeypatch):
    root, client = desktop
    choices = iter(["", str(root.parent), str(root), str(root / "project")])

    def select(workspace, kind):
        assert workspace == root and kind == "local"
        return next(choices)

    monkeypatch.setattr(native_picker, "choose_path", select)

    def pick():
        return client.post(PICK, json={"source_type": "local"}, headers=HEADERS)

    assert pick().json() == {"source": None}
    outside = pick()
    assert outside.status_code == 400 and str(root.parent) not in outside.text
    assert pick().json() == {"source": "."}
    assert pick().json() == {"source": "project"}
    assert client.get("/api/repos").json() == []


def test_picker_rejects_untrusted_or_invalid_requests(desktop, monkeypatch):
    _, client = desktop
    monkeypatch.setattr(native_picker, "choose_path", lambda *_: pytest.fail("unexpected dialog"))
    for headers in ({}, {"origin": ORIGIN}, {**HEADERS, "origin": "https://example.com"},
                    {**HEADERS, "host": "example.com", "origin": "http://example.com"}):
        assert client.post(PICK, json={"source_type": "local"}, headers=headers).status_code == 403
    for body in ({"source_type": "public_git"}, {"source_type": "local", "source": "."}):
        assert client.post(PICK, json=body, headers=HEADERS).status_code == 422
    assert not any(route.path == PICK for route in create_app(Settings(demo=True)).routes)


def test_only_one_dialog_at_a_time_and_search_api_stays_responsive(desktop, monkeypatch):
    _, client = desktop
    started, finish = Event(), Event()

    def wait(*_):
        started.set()
        assert finish.wait(5)
        return ""

    monkeypatch.setattr(native_picker, "choose_path", wait)
    params = {"json": {"source_type": "local"}, "headers": HEADERS}
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(client.post, PICK, **params)
        try:
            assert started.wait(5)
            assert client.get("/api/repos").status_code == 200
            assert client.post(PICK, **params).status_code == 409
        finally:
            finish.set()
        assert pending.result().json() == {"source": None}


def test_picker_unavailable_allows_retry(desktop, monkeypatch):
    _, client = desktop

    def fail(*_):
        raise OSError("private path")

    monkeypatch.setattr(native_picker, "choose_path", fail)
    for _ in range(2):
        response = client.post(PICK, json={"source_type": "local"}, headers=HEADERS)
        assert response.status_code == 503 and "private path" not in response.text


def test_pick_and_index_only_selected_file(desktop, monkeypatch):
    root, client = desktop
    path = root / "project" / "café #1.py"
    code = "def chosen():\r\n    return 5\r\n"
    path.write_bytes(code.encode())
    (path.parent / "sibling.py").write_text("def sibling(): return 4")
    monkeypatch.setattr(native_picker, "choose_path", lambda *args: str(path))
    payload = {"source_type": "local_file"}
    response = client.post(PICK, json=payload, headers=HEADERS)
    assert response.json() == {"source": "project/café #1.py"}
    assert client.get("/api/repos").json() == []
    job = client.post("/api/repos", json=payload | response.json()).json()
    state = wait_for_job(client, job["job_id"], {"COMPLETED", "FAILED"})
    assert state["status"] == "COMPLETED", state
    [repo] = client.get("/api/repos").json()
    assert repo["source_type"] == "local_file" and repo["source"] == response.json()["source"]
    path.unlink()
    prefix = "/api/repos/" + job["repo_id"]
    assert client.get(prefix + "/files").json() == [path.name]
    search = client.post("/api/search", json={
        "repo_id": job["repo_id"], "query": "chosen", "mode": "lexical",
    }).json()
    [hit] = search["results"]
    assert (hit["file_path"], hit["start_line"], hit["end_line"]) == (path.name, 1, 2)
    params = {"path": path.name, "index_version": search["index_version"]}
    assert client.get(prefix + "/source", params=params).json()["code"] == code


def test_single_file_policy_applies_to_dialog_and_manual_entry(desktop, monkeypatch):
    root, client = desktop
    for name in ("../other.py", ".hidden.py", "secret.py", "venv/code.py", "x.txt", "x_pb2.py"):
        target = (root / name).resolve()
        target.parent.mkdir(exist_ok=True)
        target.touch()
        monkeypatch.setattr(native_picker, "choose_path", lambda *_: str(target))
        body = {"source_type": "local_file"}
        assert client.post(PICK, json=body, headers=HEADERS).status_code == 400
        assert client.post("/api/repos", json=body | {"source": name}).status_code == 400
    assert client.get("/api/repos").json() == []


@pytest.mark.parametrize("data", [b"\0", b"\xff", b"x" * (128 * 1024 + 1)])
def test_invalid_file_cannot_publish_an_empty_index(desktop, data):
    root, client = desktop
    (root / "sample.py").write_bytes(data)
    job = client.post("/api/repos", json={"source_type": "local_file", "source": "sample.py"}).json()
    state = wait_for_job(client, job["job_id"], {"COMPLETED", "FAILED"})
    assert state["status"] == "FAILED"
    assert client.get("/api/repos").json()[0]["active_index_version"] is None
