import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from app.ingestion.github_url import github_url

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Sha = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{40}$")]


class RepositorySpec(BaseModel, extra="forbid"):
    repo_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]+$")]
    source: str
    commit_sha: Sha

    @field_validator("source")
    @classmethod
    def canonical_source(cls, value):
        return github_url(value)


class CorpusSpec(BaseModel, extra="forbid"):
    schema_version: Literal[1] = 1
    name: Text
    repositories: list[RepositorySpec] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_repositories(self):
        for values in ([repo.repo_id for repo in self.repositories],
                       [repo.source for repo in self.repositories]):
            if len(values) != len(set(values)):
                raise ValueError("Corpus repositories must have unique IDs and URLs")
        return self


class Relevance(BaseModel, extra="forbid"):
    symbol_id: Text
    grade: Annotated[int, Field(strict=True, ge=1, le=3)]
    file_path: Text
    symbol_name: Text
    start_line: Annotated[int, Field(strict=True, ge=1)]
    end_line: Annotated[int, Field(strict=True, ge=1)]
    rationale: Text

    @model_validator(mode="after")
    def valid_range(self):
        if self.end_line < self.start_line:
            raise ValueError("Relevance evidence has a reversed inclusive range")
        return self


class Review(BaseModel, extra="forbid"):
    status: Literal["draft", "approved", "rejected"] = "draft"
    reviewer: str | None = None
    reviewed_at: str | None = None
    notes: str = ""

    @model_validator(mode="after")
    def require_review_record(self):
        if self.status != "draft" and (
            not self.reviewer or not self.reviewer.strip() or not self.reviewed_at
            or re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.reviewed_at) is None
        ):
            raise ValueError("Approved/rejected judgments require a named human reviewer and date")
        if self.status != "draft":
            date.fromisoformat(self.reviewed_at)
        return self


class QueryRecord(BaseModel, extra="forbid"):
    query_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]+$")]
    repo_id: Text
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    category: Literal["behavioral", "conceptual", "exact_symbol", "configuration", "navigation"]
    split: Literal["dev", "test"]
    relevant_symbols: list[Relevance] = Field(min_length=1)
    review: Review = Field(default_factory=Review)

    @model_validator(mode="after")
    def distinct_symbols(self):
        ids = [item.symbol_id for item in self.relevant_symbols]
        if len(ids) != len(set(ids)):
            raise ValueError("A query cannot judge the same symbol twice")
        return self
