from typing import Literal

from pydantic import Field, FiniteFloat

from app.schemas.analysis import AnalysisScope
from app.schemas.search import CompareRequest, SearchResult


class Trial(AnalysisScope):
    baseline: list[SearchResult]
    results: list[SearchResult]


class ExpansionRequest(CompareRequest):
    max_terms: int = Field(default=3, ge=1, le=5, strict=True)


class Expansion(Trial):
    terms: list[str]
    dense_seeds: int


class AdapterTrial(Trial):
    state: Literal["collecting", "improved", "inconclusive"]
    simulated: bool
    training: int
    validation: int
    rank: int
    before: FiniteFloat | None = None
    after: FiniteFloat | None = None
