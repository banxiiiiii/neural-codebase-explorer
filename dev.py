"""Cross-platform local development entry point; no package/model download on startup."""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
PLATFORM = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def backend_status(python: Path) -> tuple[bool, str]:
    """Check the selected interpreter and core dependencies without starting the app."""
    if not python.is_file():
        return False, "missing, run setup"
    probe = (
        "import sys\n"
        "if sys.version_info < (3, 11): sys.exit(2)\n"
        "import fastapi, numpy, pytest, qdrant_client, ruff, tree_sitter_python, uvicorn\n"
        "print(sys.version.split()[0])"
    )
    try:
        result = subprocess.run(
            [str(python), "-I", "-B", "-c", probe], capture_output=True, timeout=20
        )
    except subprocess.TimeoutExpired:
        return False, "startup or imports timed out"
    except OSError as error:
        return False, f"cannot start: {error}. Check --env"
    if result.returncode == 2:
        return False, "requires Python 3.11 or later"
    if result.returncode:
        return False, "startup or dependency check failed, check --env or run setup"
    return True, f"ready, Python {result.stdout.decode('ascii', errors='replace').strip()}"


def demo_directory(root: Path, fresh: bool = False) -> Path:
    """Reset by rotating the demo pointer. Never delete a user or demo directory."""
    base = root.resolve() / ".local" / "demo-runs"
    if base.resolve() != base:
        raise ValueError("Demo path cannot be redirected")
    base.mkdir(parents=True, exist_ok=True)
    pointer = base / "current"
    if pointer.resolve() != pointer:
        raise ValueError("Unexpected demo pointer")
    if fresh or not pointer.exists():
        key = uuid4().hex
        directory = base / key
        directory.mkdir()
        (directory / ".demo-only").write_text(key, encoding="ascii")
        temp = base / (key + ".tmp")
        with temp.open("x", encoding="ascii") as output:
            output.write(key)
        temp.replace(pointer)
    key = pointer.read_text(encoding="ascii")
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise ValueError("Invalid demo ID")
    directory = base / key
    if (
        directory.resolve() != directory
        or (directory / ".demo-only").read_text(encoding="ascii") != key
    ):
        raise ValueError("Invalid demo marker")
    return directory


def configure_cached_ml(python: Path, process_env: dict[str, str], root: Path = ROOT) -> None:
    cache = root / ".local" / "models"
    if not (cache / "models--jinaai--jina-code-embeddings-0.5b").is_dir():
        raise ValueError(
            "No local Jina cache. See docs/embedding-validation.md or omit --cached-ml"
        )
    process_env.update(
        NCE_EMBEDDING_BACKEND="jina",
        HF_HUB_CACHE=str(cache),
        SENTENCE_TRANSFORMERS_HOME=str(cache),
        HF_HUB_OFFLINE="1",
    )
    process_env.setdefault("OMP_NUM_THREADS", "4")
    cuda = root / ".local" / "cuda-runtime"
    if process_env.get("NCE_DEVICE") == "cpu" or not (cuda / "torch" / "__init__.py").is_file():
        return
    # A blocked DLL can fail before torch imports. Keep the backend interpreter clean.
    path = os.pathsep.join(filter(None, (str(cuda), process_env.get("PYTHONPATH"))))
    try:
        result = subprocess.run(
            [
                str(python),
                "-c",
                "import torch; torch.zeros(1, device='cuda'); torch.cuda.synchronize()",
            ],
            env={**process_env, "PYTHONPATH": path},
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        reason = "probe unavailable or timed out"
    else:
        if result.returncode == 0:
            process_env["PYTHONPATH"] = path
            return
        reason = (
            "Windows Application Control blocked a DLL"
            if b"WinError 4551" in result.stderr
            else "probe failed"
        )
    print(
        f"Local CUDA runtime unavailable ({reason}). Using the base Python environment.", flush=True
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Set up, run, and check Neural Codebase Explorer locally."
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=ROOT / (".venv-" + PLATFORM),
        help="Python virtual environment directory (default: .venv-<platform>)",
    )
    parser.add_argument("command", choices=["setup", "backend", "frontend", "check", "doctor"])
    parser.add_argument("--demo", action="store_true", help="Use isolated demo data and ports")
    parser.add_argument(
        "--fresh", action="store_true", help="Start an empty demo on the next backend launch"
    )
    parser.add_argument(
        "--cached-ml",
        action="store_true",
        help="Run with Jina from .local/models and the optional local CUDA runtime",
    )
    args = parser.parse_args()
    if args.cached_ml and args.command != "backend":
        parser.error("--cached-ml is a backend option")
    if args.fresh and not (args.demo and args.command == "backend"):
        parser.error("--fresh requires --demo backend")
    if args.demo and args.command not in ("frontend", "backend"):
        parser.error("--demo applies to frontend or backend")
    environment = args.env.resolve()
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    npm = shutil.which("npm")
    node = shutil.which("node")
    process_env = os.environ.copy()
    process_env.setdefault("NCE_DATA_DIR", str(ROOT / ".local" / ("data-" + PLATFORM)))

    process_env["NCE_DEMO"] = "1" if args.demo else "0"
    if args.cached_ml:
        try:
            configure_cached_ml(python, process_env)
        except ValueError as error:
            parser.error(str(error))
    if args.demo and args.command == "backend":
        process_env.update(
            NCE_DATA_DIR=str(demo_directory(ROOT, args.fresh)),
            NCE_WORKSPACE=str(ROOT / "demo" / "workspace"),
            NCE_LLM_PROVIDER="disabled",
            NCE_LLM_ALLOW_SOURCE="0",
            HF_HUB_OFFLINE="1",
        )

    def run(command, directory):
        try:
            subprocess.run(
                [str(value) for value in command], cwd=directory, env=process_env, check=True
            )
        except OSError as error:
            parser.error(f"Cannot start {command[0]}: {error}. Run doctor to check your setup.")

    if sys.version_info < (3, 11):
        parser.error("Python 3.11 or later is required")
    node_version = ()
    if node:
        try:
            result = subprocess.run(
                [node, "--version"], capture_output=True, text=True, check=True, timeout=10
            )
            node_version = tuple(
                int(part) for part in result.stdout.strip().removeprefix("v").split(".")
            )
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    node_ready = node_version >= (22, 12)
    if args.command == "doctor":
        backend_ready, status = backend_status(python)
        modules = ROOT / "frontend" / "node_modules"
        frontend_ready = all(
            (modules / package / "package.json").is_file() for package in ("vite", "typescript")
        )
        print(f"Platform: {PLATFORM}\nLauncher Python: {sys.version.split()[0]}")
        print(f"Backend environment: {python} ({status})")
        print(f"npm: {npm or 'install Node.js 22.12+ and open a new terminal'}")
        print(
            f"Node: {'.'.join(map(str, node_version)) if node_version else 'unavailable'} (requires 22.12+)"
        )
        print(f"Vite and TypeScript: {'installed' if frontend_ready else 'missing, run setup'}")
        print(f"Data directory: {process_env['NCE_DATA_DIR']}")
        return 0 if backend_ready and npm and node_ready and frontend_ready else 1
    if not npm or not node_ready:
        parser.error("Install Node.js 22.12+ (including npm), then open a new terminal")
    if args.command == "setup":
        if not python.is_file():
            if environment.exists():
                parser.error(
                    "Environment exists but has no native Python; choose another --env directory"
                )
            run([sys.executable, "-m", "venv", environment], ROOT)
        run([python, "-m", "pip", "install", "-e", ".[dev]"], ROOT / "backend")
        run([npm, "ci"], ROOT / "frontend")
    elif args.command == "frontend":
        run([npm, "run", "dev"], ROOT / "frontend")
    else:
        if not python.is_file():
            parser.error("Backend environment is missing; run setup first")
        if args.command == "backend":
            print(f"Storage: {process_env['NCE_DATA_DIR']}", flush=True)
            run(
                [
                    python,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8017" if args.demo else "8000",
                    "--reload",
                ],
                ROOT / "backend",
            )
        else:
            # Checks never opt into pretrained downloads, live Git, or generation.
            process_env.update(
                NCE_EMBEDDING_BACKEND="offline",
                NCE_LLM_PROVIDER="disabled",
                NCE_LLM_ALLOW_SOURCE="0",
                NCE_TEST_PRETRAINED="0",
                NCE_TEST_ML="0",
                NCE_RERANKER="disabled",
                NCE_TEST_PUBLIC_GIT="0",
            )
            run(
                [
                    python,
                    "-m",
                    "pytest",
                    "-m",
                    "not pretrained",
                    "--strict-markers",
                    "-o",
                    "faulthandler_timeout=30",
                ],
                ROOT / "backend",
            )
            run([python, "-m", "ruff", "check", "."], ROOT / "backend")
            run(
                [python, "-m", "ruff", "check", "--config", "pyproject.toml", "../dev.py"],
                ROOT / "backend",
            )
            run([npm, "test"], ROOT / "frontend")
            run([npm, "run", "build"], ROOT / "frontend")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
    except KeyboardInterrupt:
        raise SystemExit(130) from None
