from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

LineNumber = Annotated[int, Field(ge=1)]


class SourceRange(BaseModel, frozen=True):
    start_line: LineNumber
    end_line: LineNumber

    @model_validator(mode="after")
    def ordered(self) -> "SourceRange":
        if self.end_line < self.start_line:
            raise ValueError("end_line must be on or after start_line")
        return self


class CodeChunk(SourceRange):
    chunk_id: str
    repo_id: str
    index_version: str
    commit_sha: str
    file_path: str
    language: Literal["python"] = "python"
    symbol_id: str
    symbol_name: str
    chunk_type: Literal["function", "method", "class", "module", "subchunk"]
    code: str
    embedding_text: str
    content_hash: str
