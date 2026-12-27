"""Offline checks for the project launcher and version control boundaries."""

import os
import shutil
import subprocess
import sys
from runpy import run_path

import pytest

from app.config import PROJECT_ROOT


@pytest.mark.parametrize(
    "scenario, expected, message",
    [
        ("ready", 0, "ready, Python 3.12.1"),
        ("missing", 1, "missing, run setup"),
        ("blocked", 1, "cannot start"),
        ("timeout", 1, "timed out"),
        ("old", 1, "requires Python 3.11"),
        ("imports", 1, "dependency check failed"),
        ("frontend", 1, "Vite and TypeScript: missing"),
        ("node_timeout", 1, "Node: unavailable"),
    ],
)
def test_doctor(tmp_path, monkeypatch, capsys, scenario, expected, message):
    main = run_path(str(PROJECT_ROOT / "dev.py"))["main"]
    monkeypatch.setitem(main.__globals__, "ROOT", tmp_path)
    environment = tmp_path / "selected"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if scenario != "missing":
        python.parent.mkdir(parents=True)
        python.touch()
    for package in ("vite", "typescript"):
        if scenario == "frontend" and package == "vite":
            continue
        manifest = tmp_path / "frontend" / "node_modules" / package / "package.json"
        manifest.parent.mkdir(parents=True)
        manifest.touch()

    def probe(command, *, timeout, **kwargs):
        if command == ["node", "--version"]:
            if scenario == "node_timeout":
                raise subprocess.TimeoutExpired(command, timeout)
            return subprocess.CompletedProcess(command, 0, stdout="v22.12.0")
        assert command[:4] == [str(python.resolve()), "-I", "-B", "-c"]
        assert scenario != "missing"
        if scenario == "blocked":
            raise PermissionError("launch blocked")
        if scenario == "timeout":
            raise subprocess.TimeoutExpired(command, timeout)
        code = {"old": 2, "imports": 1}.get(scenario, 0)
        return subprocess.CompletedProcess(command, code, stdout=b"3.12.1\n")

    monkeypatch.setattr(sys, "argv", ["dev.py", "--env", str(environment), "doctor"])
    monkeypatch.setattr(shutil, "which", lambda name: name)
    monkeypatch.setattr(subprocess, "run", probe)
    assert main() == expected
    assert message in capsys.readouterr().out


@pytest.mark.skipif(not shutil.which("git"), reason="Git is optional for running the app")
def test_gitignore_keeps_runtime_files_out_of_source(tmp_path):
    # Exercise only the project rules, independent of the developer's index or global ignores.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    subprocess.run(["git", "init", "-q", "--template="], cwd=tmp_path, env=env, check=True)
    shutil.copyfile(PROJECT_ROOT / ".gitignore", tmp_path / ".gitignore")
    private = [
        ".git-local/config",
        ".aws/credentials",
        ".codex/config.toml",
        ".agents/local",
        ".env",
        "frontend/.env.local",
        "server.key",
        "cert.pem",
        ".local/benchmark/workspace/repo/main.py",
        "fixtures/.nce-git-temp/repo/source.py",
        "state.db-wal",
        "data/index.sqlite3",
        "model.safetensors",
        "pytorch_model.bin",
        "backend/build/lib/app/main.py",
        "frontend/node_modules/vite/package.json",
    ]
    public = [
        ".env.example",
        "AGENTS.md",
        "fixtures/sample_python_repo/forecast.py",
        "backend/app/ml/intent_model.json",
        "backend/app/ml/evaluation.json",
        "frontend/package-lock.json",
        "experiments/dataset.jsonl",
    ]
    result = subprocess.run(
        ["git", "check-ignore", "--", *private, *public],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.splitlines() == private
