from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

LocalSource = Literal["local", "local_file"]
ImportSource = LocalSource | Literal["public_git"]


class PickerRequest(BaseModel, extra="forbid"):
    source_type: LocalSource


class PickerResponse(BaseModel):
    source: str | None


class Repository(BaseModel, frozen=True):
    repo_id: str
    source_type: ImportSource
    display_name: str
    source: str
    active_index_version: str | None = None
    commit_sha: str | None = None


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    CLONING = "CLONING"
    SCANNING = "SCANNING"
    PARSING = "PARSING"
    EMBEDDING = "EMBEDDING"
    INDEXING = "INDEXING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class IndexJob(BaseModel, frozen=True):
    job_id: str
    repo_id: str
    status: JobStatus
    progress: float | None = Field(default=None, ge=0, le=1)
    error: str | None = None


class RepositoryImport(BaseModel, extra="forbid"):
    source_type: ImportSource = "local"
    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]


class ImportResponse(BaseModel):
    repo_id: str
    job_id: str


class SourceFile(BaseModel):
    file_path: str
    index_version: str
    commit_sha: str
    code: str
