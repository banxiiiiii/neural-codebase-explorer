from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.code_chunk import SourceRange
from app.schemas.repository import JobStatus

DiagnosticCode = Literal[
    "syntax_error", "missing_syntax", "definition_omitted", "module_statement_omitted",
    "line_omitted",
]
MAX_PARSER_DIAGNOSTICS = 100


class ParserDiagnostic(SourceRange):
    code: DiagnosticCode
    file_path: str
    message: str
    symbol_name: str | None = Field(default=None, max_length=160)


class ParserReport(BaseModel, frozen=True):
    records: tuple[ParserDiagnostic, ...] = Field(max_length=100)
    counts: dict[DiagnosticCode, int]
    truncated: bool


ScanCode = Literal[
    "hidden_entry", "excluded_path", "symlink", "unsupported_language", "sensitive_file",
    "generated_file", "oversized_file", "binary_file", "non_utf8", "invalid_path",
    "special_file", "read_error", "scan_limit", "source_limit", "unsupported_platform",
]


class ScanDiagnostic(BaseModel, frozen=True):
    code: ScanCode
    file_path: str
    message: str


class ScanReport(BaseModel, frozen=True):
    records: tuple[ScanDiagnostic, ...] = Field(max_length=100)
    counts: dict[ScanCode, int]
    truncated: bool
    accepted_files: int = Field(ge=0)
    accepted_bytes: int = Field(ge=0)
    complete: bool


class IndexDiagnostics(BaseModel, frozen=True):
    scanner: ScanReport | None = None
    parser: ParserReport | None = None


class DiagnosticsResponse(BaseModel):
    scope: Literal["snapshot", "job"]
    repo_id: str
    index_version: str | None
    job_id: str | None = None
    job_status: JobStatus | None = None
    report: IndexDiagnostics | None
