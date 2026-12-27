"""Native selection runs on the main thread of a short-lived, isolated interpreter."""

import json
import subprocess
import sys
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, HTTPException, Request

from app.ingestion.file_scanner import ImportProblem, resolve_repository
from app.schemas.repository import LocalSource, PickerRequest, PickerResponse


def choose_path(workspace: Path, source_type: LocalSource) -> str:
    result = subprocess.run(
        [sys.executable, "-I", str(Path(__file__).with_name("picker_dialog.py")),
         str(workspace), source_type],
        capture_output=True, check=True, timeout=300,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return json.loads(result.stdout)


def picker_router(workspace: Path) -> APIRouter:
    router = APIRouter()
    lock = Lock()

    @router.post("/api/imports/pick")
    def pick(body: PickerRequest, request: Request) -> PickerResponse:
        # Native UI belongs to the local desktop. Reject cross-site form posts and
        # untrusted Host values, including when accessed through the Vite proxy.
        hosts = {"localhost", "127.0.0.1", "::1"}
        if (
            not request.client or request.client.host not in hosts
            or request.url.hostname not in hosts
            or request.headers.get("origin") != f"{request.url.scheme}://{request.url.netloc}"
            or request.headers.get("x-nce-picker") != "1"
        ):
            raise HTTPException(403, "Open the picker from the local Explorer window.")
        if not lock.acquire(blocking=False):
            raise HTTPException(409, "A picker is already open. Finish that selection first.")
        try:
            try:
                selected = choose_path(workspace, body.source_type)
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                raise HTTPException(503, "Picker unavailable. Enter a workspace path manually.") from exc
            if not selected:
                return PickerResponse(source=None)
            try:
                path = resolve_repository(workspace, selected, single_file=body.source_type == "local_file")
            except ImportProblem as exc:
                raise HTTPException(400, str(exc)) from exc
            source = path.relative_to(workspace).as_posix()
            if len(source) > 4096 or source.strip() != source or "\n" in source or "\r" in source:
                raise HTTPException(400, "This path cannot be represented in the import field.")
            return PickerResponse(source=source)
        finally:
            lock.release()

    return router
