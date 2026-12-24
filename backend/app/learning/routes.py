from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field


class Scope(BaseModel, extra="forbid"):
    repo_id: str = Field(min_length=1, max_length=128)
    index_version: str = Field(min_length=1, max_length=128)


class Vote(Scope):
    session: str = Field(min_length=1, max_length=64)
    symbol_id: str = Field(min_length=1, max_length=128)
    label: int = Field(ge=-1, le=1, strict=True)


class Switch(Scope):
    expected: int | None
    target: int | None
    action: Literal["activate", "rollback"]


def register(app, active, learning):
    def key(repo, version):
        return learning().key(repo, active(repo, version))

    @app.post("/api/feedback")
    def feedback(body: Vote):
        try:
            return learning().vote(
                key(body.repo_id, body.index_version),
                body.index_version,
                body.session,
                body.symbol_id,
                body.label,
            )
        except ValueError as exc:
            raise HTTPException(409, "Feedback expired. Search again.") from exc

    @app.get("/api/rankers")
    def rankers(repo_id: str, index_version: str):
        return learning().status(key(repo_id, index_version))

    @app.post("/api/rankers")
    def change(body: Switch):
        try:
            return learning().change(
                key(body.repo_id, body.index_version),
                body.expected,
                body.target,
                body.action == "rollback",
            )
        except ValueError as exc:
            raise HTTPException(
                409, "Ranking profile changed or unavailable. Refresh models."
            ) from exc
