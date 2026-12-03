"""Bounded indexing findings, independent from storage, HTTP, and model backends."""

from collections import Counter

from app.schemas.diagnostics import (
    MAX_PARSER_DIAGNOSTICS,
    DiagnosticCode,
    ParserDiagnostic,
    ScanCode,
    ScanDiagnostic,
    ScanReport,
)
from app.schemas.diagnostics import ParserReport as ParserReport

MESSAGES: dict[DiagnosticCode, str] = {
    "syntax_error": "Parser recovered from invalid syntax; affected code may be omitted.",
    "missing_syntax": "Parser recovered a missing token; affected code may be omitted.",
    "definition_omitted": "An invalid or unnamed definition was omitted.",
    "module_statement_omitted": "A top-level statement overlapping invalid syntax was omitted.",
    "line_omitted": "A physical source line exceeded the byte budget and was omitted.",
}


class DiagnosticCollector:
    def __init__(self, limit: int = MAX_PARSER_DIAGNOSTICS) -> None:
        if not 0 <= limit <= MAX_PARSER_DIAGNOSTICS:
            raise ValueError("Diagnostic limit must be between 0 and 100")
        self._limit = limit
        self._records: list[ParserDiagnostic] = []
        self._counts: Counter[DiagnosticCode] = Counter()

    def add(self, code: DiagnosticCode, file_path: str, start: int, end: int,
            symbol_name: str | None = None) -> None:
        self._counts[code] += 1
        if len(self._records) < self._limit:
            if symbol_name and len(symbol_name) > 160:
                symbol_name = symbol_name[:159] + "…"
            self._records.append(ParserDiagnostic(
                code=code, file_path=file_path, start_line=start, end_line=end,
                message=MESSAGES[code], symbol_name=symbol_name,
            ))

    def report(self) -> ParserReport:
        return ParserReport(records=tuple(self._records), counts=dict(self._counts),
                            truncated=sum(self._counts.values()) > len(self._records))


class ScanCollector:
    def __init__(self) -> None:
        self._records: list[ScanDiagnostic] = []
        self._counts: Counter[ScanCode] = Counter()

    def add(self, code: ScanCode, path: str) -> None:
        self._counts[code] += 1
        if len(self._records) < 100:
            self._records.append(ScanDiagnostic(
                code=code, file_path=path, message="Entry skipped: " + code.replace("_", " ") + ".",
            ))

    def report(self, files: dict[str, str], *, complete: bool) -> ScanReport:
        return ScanReport(
            records=tuple(self._records), counts=dict(self._counts),
            truncated=sum(self._counts.values()) > len(self._records),
            accepted_files=len(files), accepted_bytes=sum(len(code.encode("utf-8"))
                                                          for code in files.values()),
            complete=complete,
        )


def merge_scan_reports(report: ScanReport, omissions: ScanReport) -> ScanReport:
    """Archive links/special entries were never materialized for filesystem scanning."""
    counts = Counter(report.counts)
    counts.update(omissions.counts)
    records = (*omissions.records, *report.records)
    return report.model_copy(update={
        "records": records[:100], "counts": dict(counts),
        "truncated": report.truncated or omissions.truncated or len(records) > 100,
        "complete": report.complete and omissions.complete,
    })
