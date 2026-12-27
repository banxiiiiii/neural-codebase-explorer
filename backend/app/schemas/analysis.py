"""Versioned, source-linked analysis without duplicating source text."""

from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat

from app.schemas.code_chunk import SourceRange
from app.schemas.search import SimilarRequest


class AnalysisScope(BaseModel, extra="forbid"):
    repo_id: str = Field(min_length=1, max_length=128)
    index_version: str = Field(min_length=1, max_length=128)


class AnomalyRequest(AnalysisScope):
    top_k: int = Field(default=8, ge=1, le=50, strict=True)


class SymbolRef(SourceRange):
    symbol_id: str
    symbol_name: str
    chunk_id: str
    file_path: str


class ScoredSymbol(BaseModel):
    source: SymbolRef
    score: FiniteFloat = Field(ge=0, le=1)


class GraphLink(ScoredSymbol):
    relations: list[str]
    via: SymbolRef | None


class GraphResponse(AnalysisScope):
    results: list[GraphLink]


class GraphMetrics(BaseModel):
    edges: int
    pairs: int
    validation: int
    baseline: FiniteFloat | None = None
    learned: FiniteFloat | None = None


class LearnedNeighbor(BaseModel):
    source: SymbolRef
    cosine: FiniteFloat
    baseline: FiniteFloat
    relations: list[str]


class LearnedGraphResponse(AnalysisScope):
    metrics: GraphMetrics
    results: list[LearnedNeighbor]


class ImpactRequest(SimilarRequest):
    change: Literal["signature", "behavior"] = "signature"


class Step(BaseModel):
    relation: str
    source: SymbolRef


class Impact(BaseModel):
    path: list[Step] = Field(min_length=1, max_length=3)
    score: FiniteFloat = Field(ge=0, le=1)


class ImpactResponse(AnalysisScope):
    count: int
    results: list[Impact]


class Clone(ScoredSymbol):
    syntax: FiniteFloat
    operations: FiniteFloat
    cosine: FiniteFloat


class CloneResponse(AnalysisScope):
    eligible: bool
    results: list[Clone]


class Difference(BaseModel):
    metric: str
    value: int
    median: FiniteFloat


class Anomaly(ScoredSymbol):
    differences: list[Difference]


class AnomalyResponse(AnalysisScope):
    count: int
    minimum: int
    results: list[Anomaly]
