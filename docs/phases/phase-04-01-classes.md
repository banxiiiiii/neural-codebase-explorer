# Task 4.1 — Standalone class chunks

Date: 2026-11-28  
State: Verified complete. Phase 4 remains in progress; stop at this checkpoint.

## Focus and implementation

Add searchable Python class definitions without losing existing functions or
methods. Only task 4.1 was implemented.

`backend/app/ingestion/chunker.py` now walks definitions with an explicit kind:
function, method, or class. Valid classes emit a complete contiguous source chunk
before traversal continues into their bodies. Nested classes and methods remain
separate chunks with qualified names. Decorated classes include decorator lines;
original indentation, Unicode, and CRLF content are preserved. Invalid class
definitions are omitted while valid methods inside them can still be recovered.

Class IDs have a dedicated namespace and duplicate ordinal counter. Existing
function/method ID formulas are unchanged, including when a class and function
share a name. Chunking version is now `python-definitions-v2-classes`; the worker's
existing version hashing triggers a new index when reimporting unchanged source.
Old completed snapshots remain usable until reindexing activates a replacement.

## Module boundaries

- The chunker owns definition traversal, source ranges, chunk kinds, and IDs.
- Existing worker/storage modules persist and version the resulting chunks without
  knowing class extraction rules; they needed no implementation changes.
- Existing schemas already allow class chunks. Search/source response fields and
  frontend wire types remain unchanged. Architecture/API docs describe the new hits.

## Verification

| Check | Result |
| --- | --- |
| Focused chunker tests | 6 passed |
| Backend `python -m pytest -m 'not pretrained'` | 45 passed, 5 POSIX skips, 2 deselected |
| `ruff check .` | Passed |
| Cached/offline `NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained` | 2 passed |
| Frontend `npm test` | 5 passed |
| Frontend `npm run build` | Passed, including TypeScript checking |

New/updated tests cover decorated and nested classes, empty classes, multiline
bases, Unicode/CRLF ranges, duplicate class names, callable-ID compatibility,
serialization, and recovery of valid methods from a malformed class.

A persistence/API test simulates an old function-only snapshot, restarts with the
new chunker, reimports unchanged source, opens the exact class source range, rejects
the stale version, and restores identical class results after another restart.
Cached Jina checks still rank the existing normalization query correctly and retain
identical results across restart with the expanded class/function corpus.

## Limits and continuation

Class chunks currently contain full definitions, including method bodies. They
can overlap method hits and can exceed the model input cap: bounded splitting is
task 4.3 and result grouping is task 4.7. Function-local classes and module-level
statement chunks were not added. Parser diagnostics remain task 4.5.

Five production scanner checks still require POSIX. Browser acceptance remains
deferred to the user. No pretrained weights were downloaded in this increment.
The existing Starlette/httpx deprecation warning remains.

Next task: **4.2 — Module-level chunks**, as listed in [ROADMAP.md](../../ROADMAP.md).
Resume from the current chunker and retain class/method IDs and exact source ranges.
