# Task 4.6 — Scanner diagnostics and saved reports

Date: 2026-11-28  
State: Implemented; portable automated checks pass. Production scanner checks
remain pending on POSIX. Completed with tasks 4.7–4.8 at the user's request.

## Focus and behavior

Explain omissions during import, retain useful details when an attempt fails,
and keep completed-index diagnostics attached to the exact captured source.
Section 6 repository/job/search/source shapes remain unchanged; two additive
diagnostic endpoints and matching frontend types provide reporting.

`scan_python_report` returns `ScanResult(files, report)` using the existing
workspace-anchored POSIX descriptor/no-follow protections. It classifies hidden,
excluded, symlink, unsupported-language, sensitive, generated, oversized, binary,
non-UTF-8, invalid-path, special-file, and unreadable entries. Traversal/source
limits and unsupported platforms fail with an incomplete report. Individual
unreadable entries/subdirectories are skipped with findings; unreadable roots fail.
`scan_python` remains a files-only wrapper for compatibility.

Scanner and parser collectors each retain at most 100 records while counting all
events. Scanner reports include accepted file/UTF-8 byte totals and completion
status. Excluded directories count once; unseen descendants are not enumerated.
Scanner samples follow traversal order. Parser records preserve one-based inclusive
ranges and bounded symbol hints. Fixed messages contain no copied source excerpts
or raw exception details. Paths and hints remain source-controlled text.

SQLite schema 2 adds version and job diagnostic tables, migrating schema 1 without
rewriting existing source/vectors/jobs. Historical missing reports remain null.
Unknown schema versions and workspace mismatches fail startup. Chunking version
`python-definitions-v7-reports` ensures reimport of older indexes collects reports.

The worker saves scanner/parser details during an attempt before embedding or
publication. A failed attempt retains available reports, including partial parser
work when a chunk limit is reached. The immutable completed report commits with
source/chunks/active pointer/job completion in the publication transaction; failed
publication leaves the old report and source intact. Startup restores saved reports
without scanning or embedding again. Interrupted jobs retain saved partial reports.

Cached imports reuse saved parser details/vectors. Their current scan report belongs
to the new job; the completed snapshot's original report is not rewritten. Thus a
newly excluded generated file can change attempt findings without changing the
accepted source/version. Job reports do not pin vectors or historical versions.
Foreign keys remove reports with their evicted jobs or obsolete versions.

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `schemas/diagnostics.py` | Shared validated wire/storage models and code unions |
| `ingestion/diagnostics.py` | Fixed messages, bounded collection, aggregate counts |
| `ingestion/file_scanner.py` | Safe capture, exclusion classification, scan reports/errors |
| `storage/sqlite.py`, `storage/store.py` | Migration, independent attempt persistence, transactional snapshot reporting, restore/retention |
| `workers/indexing_worker.py` | Stage aggregation, cached reuse, publication/failure lifecycle |
| `main.py` | Job diagnostics and version-guarded snapshot diagnostics endpoints |
| `frontend/src/api.ts` | Matching interfaces and encoded endpoint requests |
| `frontend/src/diagnostics.tsx`, `main.tsx` | Reusable panels, availability/cap/failed states, repository/version request guards |

The snapshot endpoint uses the same completed-version guard as source: unknown
repository 404, missing/stale index 409. Job diagnostics identify a retained attempt
and nullable candidate version, which may never be published; unknown/evicted jobs
return 404. Null stages are distinguished from clean empty reports. React escapes
diagnostic strings and offers no links to uncaptured skipped/failed source.
See [API contract](../api-contract.md) and [storage operations](../storage.md).

## Verification and limits

The combined batch passed **110 ordinary backend tests**, with **8 POSIX skips**
and 2 pretrained tests deselected. Ruff passed. Both cache-only real Jina tests
passed without downloads. Frontend: **9 tests passed**, production build and
TypeScript checking passed. Commands/environment are recorded in the
[integration report](phase-04-08-integration.md).

`test_reporting.py` covers success, cache/restart restoration, current scan versus
immutable snapshot reports, caps/totals through SQLite, failed scan/embedding/chunk
limit/publication, unknown/pending/stale states, concurrent completed-snapshot reads,
v1 migration/reindex, unknown schemas, interrupted-job recovery, and cascade retention.
Storage tests use real SQLite/Qdrant and controlled capture with injected encoders.
Scanner pure-helper tests run on Windows. Three new production report/limit cases
join the POSIX-only suite and were skipped here, not certified by injection.

Reports explain discovery and parser omission events rather than exhaustive linting
or secret detection. Counts can overlap; failed parser reports can be partial.
Abrupt termination can leave a stage unavailable if it was not saved yet. Browser
interaction/visual acceptance remains deferred to the user; native Windows scanning
remains unsupported. The existing Starlette/httpx deprecation warning remains.
