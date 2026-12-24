"""Explicit Windows developer smoke test with both real services on the demo ports."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from runpy import run_path
from time import monotonic, sleep
from uuid import uuid4

import httpx
import pytest

from app.config import PROJECT_ROOT

pytestmark = [
    pytest.mark.pretrained,
    pytest.mark.skipif(
        os.getenv("NCE_TEST_PROXY") != "1", reason="requires local demo ports and cached Jina"
    ),
]


def test_demo_proxy():
    key = uuid4().hex
    directory = PROJECT_ROOT / ".local" / "demo-runs" / key
    directory.mkdir(parents=True)
    (directory / ".demo-only").write_text(key, encoding="ascii")
    env = dict(
        os.environ,
        NCE_DEMO="1",
        NCE_WORKSPACE=str(PROJECT_ROOT / "demo" / "workspace"),
        NCE_DATA_DIR=str(directory),
        NCE_RERANKER="disabled",
        NCE_LLM_PROVIDER="disabled",
        HF_HUB_OFFLINE="1",
    )
    run_path(str(PROJECT_ROOT / "dev.py"))["configure_cached_ml"](Path(sys.executable), env)
    commands = [
        ("backend", [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8017"]),
        (
            "frontend",
            [shutil.which("node"), "node_modules/vite/bin/vite.js", "--host", "127.0.0.1"],
        ),
    ]
    processes = []
    try:
        with httpx.Client(
            base_url="http://127.0.0.1:5177/api/", timeout=120, trust_env=False
        ) as client:
            for port in (5177, 8017):
                import socket

                with socket.socket() as probe:
                    probe.bind(("127.0.0.1", port))
            for folder, cmd in commands:
                processes.append(subprocess.Popen(cmd, cwd=PROJECT_ROOT / folder, env=env))
            deadline = monotonic() + 40
            while monotonic() < deadline:
                assert all(p.poll() is None for p in processes)
                try:
                    if client.get("ml/status").is_success:
                        break
                except httpx.TransportError:
                    pass
                sleep(0.5)
            status = client.get("ml/status").raise_for_status().json()
            assert status["demo"] and client.get("repos").json() == []
            assert client.get("http://127.0.0.1:8017/api/repos").status_code == 409
            job = (
                client.post("repos", json={"source": "sample_python_repo"})
                .raise_for_status()
                .json()
            )
            deadline = monotonic() + 180
            while monotonic() < deadline:
                state = client.get("jobs/" + job["job_id"]).json()
                if state["status"] in ("COMPLETED", "FAILED"):
                    break
                sleep(0.5)
            assert state["status"] == "COMPLETED", state
            query = dict(
                repo_id=job["repo_id"],
                query="Where do we normalize inputs before forecasting?",
                mode="hybrid",
                feedback=True,
            )
            result = client.post("search", json=query).raise_for_status().json()
            scope = dict(repo_id=job["repo_id"], index_version=result["index_version"])
            assert result["results"][0]["symbol_name"] == "normalize_inputs"
            print("Demo encoder", client.get("ml/status").raise_for_status().json()["encoder"])
            replay = client.post("demo/replay", json=scope).raise_for_status().json()
            print("Simulated groups", replay)
            assert replay["submitted"] == 30
            deadline = monotonic() + 15
            while monotonic() < deadline:
                status = client.get("rankers", params=scope).json()
                if status["runs"] and status["runs"][0]["state"] != "training":
                    break
                sleep(0.1)
            run = status["runs"][0]
            print("Demo candidate", run)
            assert status["active"] is None and run["state"] in ("ready", "inconclusive")
            if run["state"] == "ready":
                change = dict(**scope, expected=None, target=run["id"], action="activate")
                client.post("rankers", json=change).raise_for_status()
                assert (
                    client.post("search", json=dict(**query, adaptive=True)).json()["profile"]
                    == run["id"]
                )
                change.update(expected=run["id"], target=None, action="rollback")
                assert client.post("rankers", json=change).json()["active"] is None
    finally:
        for process in reversed(processes):
            process.terminate()
            process.wait(timeout=20)
