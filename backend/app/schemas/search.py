from typing import Annotated, Literal

from pydantic import BaseModel, Field, FiniteFloat, StringConstraints

from .code_chunk import SourceRange


class SearchRequest(BaseModel, extra="forbid"):
    repo_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    mode: Literal["lexical", "dense", "hybrid"] = "dense"
    top_k: Annotated[int, Field(strict=True, ge=1, le=50)] = 10
    rerank: bool = False


class SearchResult(SourceRange):
    chunk_id: str
    symbol_id: str
    file_path: str
    symbol_name: str
    commit_sha: str
    code: str
    score: FiniteFloat


class SearchResponse(BaseModel):
    repo_id: str
    index_version: str
    query: str
    results: list[SearchResult]
    latency_ms: float
