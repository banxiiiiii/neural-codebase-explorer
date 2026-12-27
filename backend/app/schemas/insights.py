from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat


class Confidence(BaseModel):
    state: Literal["collecting", "inconclusive", "ready", "unavailable"]
    groups: int = 0
    train: int = 0
    validation: int = 0
    brier: FiniteFloat | None = None
    baseline: FiniteFloat | None = None
    estimates: dict[str, FiniteFloat] = Field(default_factory=dict)
    simulated: bool = False


class Suggestion(BaseModel):
    symbol_id: str
    reason: Literal["uncertainty", "disagreement", "margin"]


class Contribution(BaseModel):
    name: str
    value: FiniteFloat


class Rationale(BaseModel):
    method: Literal["dense", "lexical", "hybrid", "neural", "adaptive"]
    total: FiniteFloat
    contributions: list[Contribution]
    original_rank: int | None = None
