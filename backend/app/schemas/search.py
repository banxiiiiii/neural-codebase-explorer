from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, FiniteFloat, StringConstraints

from .code_chunk import SourceRange
from .insights import Confidence, Rationale, Suggestion


class SearchRequest(BaseModel, extra="forbid"):
    repo_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    mode: Literal["lexical", "dense", "hybrid", "auto"] = "dense"
    top_k: Annotated[int, Field(strict=True, ge=1, le=50)] = 10
    rerank: bool = False
    feedback: bool = False
    adaptive: bool = False


class SearchResult(SourceRange):
    chunk_id: str
    symbol_id: str
    file_path: str
    symbol_name: str
    commit_sha: str
    code: str
    score: FiniteFloat


class Ranking(BaseModel):
    method: str
    device: str | None = None
    model: str | None = None
    revision: str | None = None
    fallback: str | None = None
    original_ranks: dict[str, int]
    original_scores: dict[str, FiniteFloat]
    elapsed_ms: float


class Intent(StrEnum):
    EXACT = "exact_symbol"
    SEMANTIC = "semantic"
    TEST = "test_discovery"
    CLASS = "class_discovery"
    SIMILAR = "similarity"


class IntentPrediction(BaseModel):
    label: Intent
    score: FiniteFloat = Field(ge=0, le=1)


class UncertainIntent(BaseModel):
    label: Literal["uncertain"] = "uncertain"


class Route(BaseModel):
    mode: Literal["lexical", "dense", "hybrid"]
    reason: str


class SearchResponse(BaseModel):
    repo_id: str
    index_version: str
    query: str
    results: list[SearchResult]
    latency_ms: float
    intent: IntentPrediction | UncertainIntent | None = None
    route: Route | None = None
    ranking: Ranking | None = None
    session: str | None = None
    profile: int | None = None
    confidence: Confidence | None = None
    suggestion: Suggestion | None = None
    rationales: dict[str, Rationale] | None = None

class SimilarRequest(BaseModel, extra="forbid"):
    repo_id: str = Field(min_length=1, max_length=128)
    index_version: str = Field(min_length=1, max_length=128)
    symbol_id: str = Field(min_length=1, max_length=128)
    top_k: int = Field(default=8, ge=1, le=50, strict=True)

class CompareRequest(BaseModel, extra="forbid"):
    repo_id: str = Field(min_length=1, max_length=128)
    index_version: str = Field(min_length=1, max_length=128)
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    top_k: int = Field(default=10, ge=1, le=50, strict=True)
