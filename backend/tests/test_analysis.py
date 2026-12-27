import pytest
from fastapi.testclient import TestClient
from test_persistence import application, index

from app.config import Settings
from app.exploration.anomalies import isolation_scores


@pytest.fixture
def analyzed(tmp_path):
    (tmp_path / "repo").mkdir()
    files = {
        "engine.py": """from tools import ramp as transform
class Base:
    pass
class Engine(Base):
    def run(self, value):
        return self.prepare(value)
    @staticmethod
    def prepare(value):
        return transform(value)
def scale(distance):
    return distance * 37
def compress(distance):
    return distance / 37
def average(values):
    return sum(values) / len(values)
def mean(data):
    total = 0
    for sample in data:
        total += sample
    return total / len(data)
def other(values):
    return max(values) / len(values)
def dispatch():
    return {"ramp": transform, "scale": scale}
def percent(rate):
    return f"{rate:.1%}"
def currency(rate):
    return f"{rate:.2f}"
def launch():
    return ambiguous()
def ambiguous(): return 1
def ambiguous(): return 2
""",
        "tools.py": """raise RuntimeError("never run imported code")
def ramp(size):
    return size * 37
def unusual(a,b,c,d,e,f):
    for i in a:
        if i:
            while b:
                if c:
                    print(sum(a), max(a))
                    break
    return 9
"""
        + "".join(f"def ordinary_{i}(n): return n\n" for i in range(15)),
    }
    settings = Settings(workspace=tmp_path, data_dir=tmp_path / "data")
    with TestClient(application(settings, files)) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED", job
        result = client.post(
            "/api/search", json=dict(repo_id=ids["repo_id"], query="ramp", top_k=50)
        ).json()
        scope = dict(repo_id=ids["repo_id"], index_version=result["index_version"])
        names = {r["symbol_name"]: r["symbol_id"] for r in result["results"]}
        yield client, scope, names, files


def test_graph_links_and_source_ranges(analyzed):
    client, scope, names, files = analyzed
    files["tools.py"] = "changed"

    def edges(name):
        body = dict(**scope, symbol_id=names[name])
        response = client.post("/api/graph", json=body)
        assert response.status_code == 200
        return {r["source"]["symbol_name"]: r for r in response.json()["results"]}

    assert "inherits" in edges("Engine")["Base"]["relations"]
    assert "contains" in edges("Engine")["Engine.run"]["relations"]
    assert "calls" in edges("Engine.run")["Engine.prepare"]["relations"]
    assert edges("Engine.run")["ramp"]["via"]["symbol_name"] == "Engine.prepare"
    assert not edges("launch")
    imported = edges("Engine.prepare")["ramp"]
    assert "calls via import" in imported["relations"]
    assert "references" in edges("dispatch")["ramp"]["relations"]
    assert "imported by" in edges("ramp")["<module>:1"]["relations"]
    target = imported["source"]
    assert (target["start_line"], target["end_line"]) == (2, 3)
    response = client.get(
        f"/api/repos/{scope['repo_id']}/source",
        params=dict(path=target["file_path"], index_version=scope["index_version"]),
    )
    assert "return size * 37" in response.json()["code"]


def test_clone_pairs_and_exclusions(analyzed):
    client, scope, names, _ = analyzed

    def clones(name):
        return client.post("/api/clones", json=dict(**scope, symbol_id=names[name])).json()

    result = clones("ramp")
    assert result["eligible"]
    matches = {row["source"]["symbol_name"]: row for row in result["results"]}
    assert matches["scale"]["syntax"] == 1 and matches["scale"]["score"] >= 0.65
    assert not {"ramp", "compress"} & matches.keys()
    assert not clones("Engine")["eligible"]
    matches = {r["source"]["symbol_name"] for r in clones("average")["results"]}
    assert "mean" in matches and "other" not in matches
    assert "currency" not in {r["source"]["symbol_name"] for r in clones("percent")["results"]}


def test_anomaly_contributors_and_order(analyzed):
    client, scope, _, _ = analyzed
    response = client.post("/api/anomalies", json=dict(**scope, top_k=1)).json()
    assert response["count"] >= 20
    [row] = response["results"]
    assert row["source"]["symbol_name"] == "unusual"
    assert row["score"] > 0.55 and row["differences"]
    assert all(d["value"] > d["median"] for d in row["differences"])


def test_forest_is_repeatable_for_identical_and_subsampled_rows():
    assert isolation_scores([(4,)] * 10) == pytest.approx([0.5] * 10)
    rows = [(i % 3, i % 2) for i in range(200)] + [(100, 40)]
    scores = isolation_scores(rows)
    assert scores == isolation_scores(rows)
    assert max(scores) == scores[-1]


@pytest.mark.parametrize(
    "before_loop,loop_body",
    [("pass", "record(value)"), ("total = 0", "pass")],
    ids=["leaf-before-loop", "leaf-in-loop-body"],
)
def test_analysis_handles_loops_with_leaf_statements(tmp_path, before_loop, loop_body):
    (tmp_path / "repo").mkdir()
    files = {
        "fixture.py": (
            "def record(value): return value\n"
            "def process(values):\n"
            f"    {before_loop}\n"
            "    for value in values:\n"
            f"        {loop_body}\n"
            "    return record(values)\n"
        ),
    }
    settings = Settings(workspace=tmp_path, data_dir=tmp_path / "data")
    with TestClient(application(settings, files), raise_server_exceptions=False) as client:
        ids, job = index(client)
        assert job["status"] == "COMPLETED", job
        search = client.post(
            "/api/search", json=dict(repo_id=ids["repo_id"], query="process", mode="lexical")
        )
        assert search.status_code == 200, search.text
        result = search.json()
        process = next(row for row in result["results"] if row["symbol_name"] == "process")
        scope = dict(repo_id=ids["repo_id"], index_version=result["index_version"])
        body = dict(scope, symbol_id=process["symbol_id"])

        graph = client.post("/api/graph", json=body)
        assert graph.status_code == 200, graph.text
        [related] = graph.json()["results"]
        assert related["source"]["symbol_name"] == "record"
        assert related["relations"] == ["calls"]
        for endpoint in ("clones", "graph/learned", "impact"):
            response = client.post(f"/api/{endpoint}", json=body)
            assert response.status_code == 200, (endpoint, response.text)
        anomalies = client.post("/api/anomalies", json=scope)
        assert anomalies.status_code == 200, anomalies.text
        assert anomalies.json()["count"] == 2


def test_learned_graph_and_directional_impact(analyzed):
    client, scope, names, _ = analyzed
    body = dict(**scope, symbol_id=names["ramp"])
    response = client.post("/api/graph/learned", json=body)
    assert response.status_code == 200, response.text
    graph = response.json()
    assert graph["metrics"]["validation"] > 0
    assert 0 <= graph["metrics"]["learned"] <= 1
    assert graph["results"] and all(
        row["source"]["symbol_id"] != names["ramp"] for row in graph["results"]
    )
    assert graph == client.post("/api/graph/learned", json=body).json()
    isolated = client.post(
        "/api/graph/learned", json=dict(body, symbol_id=names["compress"])
    ).json()
    assert isolated["metrics"] == graph["metrics"] and not isolated["results"]
    impact = client.post("/api/impact", json=body).json()
    paths = {row["path"][-1]["source"]["symbol_name"]: row for row in impact["results"]}
    assert [step["relation"] for step in paths["Engine.run"]["path"]] == [
        "called via import by",
        "called by",
    ]
    assert "scale" not in paths
    assert not client.post("/api/impact", json=dict(body, symbol_id=names["Engine.run"])).json()[
        "results"
    ]
    changed = client.post("/api/impact", json=dict(body, change="behavior")).json()
    assert changed["results"] != impact["results"]
    assert client.post("/api/impact", json=dict(body, change="typo")).status_code == 422


@pytest.mark.parametrize(
    "name", ["graph", "clones", "anomalies", "impact", "graph/learned", "expand", "adapter"]
)
def test_analysis_requires_current_version_and_bounded_limit(analyzed, name):
    client, scope, names, files = analyzed
    body = scope.copy()
    if name in ("expand", "adapter"):
        body.update(query="ramp")
    elif name != "anomalies":
        body.update(symbol_id=names["scale"])
        assert client.post("/api/" + name, json=dict(body, symbol_id="unknown")).status_code == 404
    assert client.post("/api/" + name, json=dict(body, top_k=51)).status_code == 422
    assert client.post("/api/" + name, json=body).status_code == 200
    files.clear()
    files["new.py"] = "def now(): return True\n"
    _, job = index(client)
    assert job["status"] == "COMPLETED"
    assert client.post("/api/" + name, json=body).status_code == 409
    meta = client.get("/api/repos").json()[0]
    new = client.post(
        "/api/anomalies", json=dict(scope, index_version=meta["active_index_version"])
    ).json()
    assert new["count"] == 1 and not new["results"]
