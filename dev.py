"""Cross-platform local development entry point; no package/model download on startup."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLATFORM = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def main() -> int:
    parser = argparse.ArgumentParser(description="Set up, run, and check Neural Codebase Explorer locally.")
    parser.add_argument("--env", type=Path, default=ROOT / (".venv-" + PLATFORM),
                        help="Python virtual environment directory (default: .venv-<platform>)")
    parser.add_argument("command", choices=["setup", "backend", "frontend", "check", "doctor"])
    args = parser.parse_args()
    environment = args.env.resolve()
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    npm = shutil.which("npm")
    node = shutil.which("node")
    process_env = os.environ.copy()
    process_env.setdefault("NCE_DATA_DIR", str(ROOT / ".local" / ("data-" + PLATFORM)))

    def run(command, directory):
        subprocess.run([str(value) for value in command], cwd=directory, env=process_env, check=True)

    if sys.version_info < (3, 11):
        parser.error("Python 3.11 or later is required")
    node_version = ()
    if node:
        try:
            result = subprocess.run([node, "--version"], capture_output=True, text=True, check=True)
            node_version = tuple(int(part) for part in result.stdout.strip().removeprefix("v").split("."))
        except (OSError, ValueError, subprocess.CalledProcessError):
            pass
    node_ready = node_version >= (22, 12)
    if args.command == "doctor":
        print(f"Platform: {PLATFORM}\nPython: {sys.version.split()[0]}")
        print(f"Backend environment: {python} ({'ready' if python.is_file() else 'run setup'})")
        print(f"npm: {npm or 'install Node.js 22.12+ and open a new terminal'}")
        print(f"Node: {'.'.join(map(str, node_version)) if node_version else 'unavailable'} (requires 22.12+)")
        print(f"Data directory: {process_env['NCE_DATA_DIR']}")
        return 0 if python.is_file() and npm and node_ready else 1
    if not npm or not node_ready:
        parser.error("Install Node.js 22.12+ (including npm), then open a new terminal")
    if args.command == "setup":
        if not python.is_file():
            if environment.exists():
                parser.error("Environment exists but has no native Python; choose another --env directory")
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
            run([python, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000",
                 "--reload"], ROOT / "backend")
        else:
            # Checks never opt into pretrained downloads, live Git, or generation.
            process_env.update(NCE_EMBEDDING_BACKEND="offline", NCE_LLM_PROVIDER="disabled",
                               NCE_LLM_ALLOW_SOURCE="0", NCE_TEST_PRETRAINED="0", NCE_TEST_PUBLIC_GIT="0")
            run([python, "-m", "pytest", "-m", "not pretrained", "--strict-markers",
                 "-o", "faulthandler_timeout=30"], ROOT / "backend")
            run([python, "-m", "ruff", "check", "."], ROOT / "backend")
            run([python, "-m", "ruff", "check", "--config", "pyproject.toml", "../dev.py"], ROOT / "backend")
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
