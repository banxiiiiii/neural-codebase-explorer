from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.code_chunk import SourceRange

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class AskRequest(BaseModel, extra="forbid"):
    repo_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    top_k: Annotated[int, Field(strict=True, ge=1, le=8)] = 5
    mode: Literal["dense", "lexical", "hybrid"] = "hybrid"
    index_version: str | None = Field(default=None, max_length=128)


class CitationRef(SourceRange, extra="forbid"):
    chunk_id: Text
    start_line: Annotated[int, Field(strict=True, ge=1)]
    end_line: Annotated[int, Field(strict=True, ge=1)]
    quote: Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class Claim(BaseModel, extra="forbid"):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
    citations: list[CitationRef] = Field(min_length=1, max_length=3)


class GeneratedAnswer(BaseModel, extra="forbid"):
    abstain: bool = Field(strict=True)
    claims: list[Claim] = Field(max_length=8)


class Citation(SourceRange):
    chunk_id: str
    file_path: str
    symbol_name: str
    commit_sha: str


class AskResponse(BaseModel):
    repo_id: str
    index_version: str
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    citations: list[Citation]


class ExplanationStatus(BaseModel):
    enabled: bool
    provider: str
    model: str | None
    source_destination: Literal["none", "ollama_loopback"]
    message: str
