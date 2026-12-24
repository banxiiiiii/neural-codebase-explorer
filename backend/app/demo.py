"""Guardrails for replay into a dedicated local demo store only."""

import json
import re
from threading import Lock

from fastapi import HTTPException
from starlette.responses import JSONResponse

from app.config import PROJECT_ROOT
from app.learning.routes import Scope
from app.schemas.search import SearchRequest


def validate(settings, root=PROJECT_ROOT):
    base = (root / ".local" / "demo-runs").resolve()
    workspace = (root / "demo" / "workspace").resolve()
    folder = settings.data_dir.resolve()
    if not settings.demo:
        if folder.is_relative_to(base) or (folder / ".demo-only").exists():
            raise ValueError("Reserved demonstration storage")
        return
    if (
        base != root.resolve() / ".local" / "demo-runs"
        or workspace != root.resolve() / "demo" / "workspace"
        or settings.workspace.resolve() != workspace
        or folder.parent != base
        or not re.fullmatch(r"[a-f0-9]{32}", folder.name)
        or (folder / ".demo-only").read_text(encoding="ascii") != folder.name
        or settings.llm.provider != "disabled"
    ):
        raise ValueError("Demo requires an isolated workspace and marked data directory")


class ModeGuard:
    def __init__(self, app, demo):
        self.app = app
        self.demo = demo

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/api/"):
            marker = dict(scope["headers"]).get(b"x-nce-mode", b"normal")
            if marker != (b"demo" if self.demo else b"normal"):
                await JSONResponse({"detail": "Wrong Explorer workspace."}, status_code=409)(
                    scope, receive, send
                )
                return
        await self.app(scope, receive, send)


def register(app, active, learning):
    replay_lock = Lock()

    @app.post("/api/demo/replay")
    def replay(body: Scope):
        if not replay_lock.acquire(blocking=False):
            raise HTTPException(409, "Replay already running.")
        try:
            engine = learning()
            fixture = json.loads(
                (PROJECT_ROOT / "demo" / "simulated.json").read_text(encoding="utf8")
            )
            submitted = 0
            for query, good, bad in fixture:
                snapshot = active(body.repo_id, body.index_version)
                request = SearchRequest(repo_id=body.repo_id, mode="hybrid", top_k=50, query=query)
                results, session, _ = engine.search(request, snapshot)
                symbols = {r.symbol_name: r.symbol_id for r in results}
                if good not in symbols or bad not in symbols:
                    continue
                active(body.repo_id, body.index_version)
                for name, label in ((good, 1), (bad, -1)):
                    engine.vote(session.key, snapshot.version, session.token, symbols[name], label)
                submitted += 1
            return {"simulated": True, "submitted": submitted, "total": len(fixture)}
        finally:
            replay_lock.release()
