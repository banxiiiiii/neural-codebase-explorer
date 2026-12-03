# Task 4.8 — Phase 4 integration checkpoint

Date: 2026-11-28  
Owner: Codex  
State: All Phase 4 feature tasks implemented; available-platform automated checks
pass. POSIX production verification and deferred browser acceptance remain pending.

## Scope and completed work

The user authorized finishing the remaining Phase 4 tasks together. This batch
completes scanner/report persistence and UI (4.6), deterministic symbol/range
grouping (4.7), and integrated verification/documentation (4.8). Earlier reports
4.1–4.5 describe their historical checkpoints. Phase 5 has not started.

The complete ingestion flow captures allowed Python as data, parses class/method/
function/module chunks, splits long ranges without spanning omitted physical lines,
adds bounded embedding-only context, records bounded omission diagnostics, stages
vectors, atomically publishes metadata/source/reports, and restores matching
snapshots after restart. Search groups scored fragments without changing their
source ranges. Schema 2 migrates existing metadata; `python-definitions-v7-reports`
forces explicit reimport to collect diagnostics for older representations.

The modules remain independently replaceable: scanner for capture/reporting,
chunker for AST/ranges, splitter for line/byte budgets, context formatter for
embedding metadata, collectors for findings, embedder for vectors, selector for
ranking diversity, storage for durability, worker for orchestration, API for wire
validation, and frontend API/diagnostic/result modules for display. No imported
module is imported into Python or executed to discover symbols.

## Integration evidence

`tests/test_ingestion_flow.py` uses an original controlled CRLF source fixture with
top-level imports/calls that would fail if executed, a class and long method,
oversized physical source line, malformed definition, and valid independent function.
The capture adapter supplies a generated-file omission. Tests then use real
SQLite/Qdrant and the offline injected encoder through HTTP to verify:

- Import completes with useful valid chunks and scanner/parser findings.
- Search and diagnostics share one completed index version.
- Results contain distinct symbols, including class/method/module results.
- Every returned fragment equals its inclusive captured source slice; CRLF within
  snippets is preserved under the existing terminal-newline policy.
- Omitted lines remain in full source; skipped generated files have no preview.
- Reindex publishes changed source and its clean parser report together.
- Old-version source and diagnostic requests return 409 after replacement.
- Restart restores the new source/report/version without using the changed worktree.
- Old attempt reports remain available independently of pruned snapshot versions.

Companion reporting tests exercise migration/reindex, cached reuse, report caps,
failed candidates and atomic rollback, partial scan failures, retained interrupted
attempts, cleanup cascades, and concurrent reads while reindexing. Existing parser,
splitting/context, scanner, API, process-crash, persistence, and pretrained fixtures
remain in the regression suite. Injected scanners certify orchestration, not POSIX
filesystem protections.

## Checks performed

Environment: native Windows, Python 3.13.17 in `.local/phase1-backend`, repository
frontend dependencies and the existing npm shim. Backend TestClient requires local
asyncio socket access outside the restricted sandbox. No browser checks were run.

From `backend/`:

```powershell
../.local/phase1-backend/Scripts/python.exe -m pytest -m 'not pretrained' -q -o faulthandler_timeout=20
../.local/phase1-backend/Scripts/python.exe -m ruff check .

# Explicitly enabled cached model checks; no downloads.
$env:HF_HOME = (Resolve-Path '../.local').Path + '/huggingface'
$env:HF_HUB_OFFLINE = '1'
$env:SENTENCE_TRANSFORMERS_HOME = (Resolve-Path '../.local/models').Path
$env:NCE_TEST_PRETRAINED = '1'
$env:OMP_NUM_THREADS = '4'
../.local/phase1-backend/Scripts/python.exe -m pytest -m pretrained -v -o faulthandler_timeout=30
```

From `frontend/`, with `.local/bin` added to PATH:

```powershell
npm test
npm run build
```

| Check | Actual outcome |
| --- | --- |
| Ordinary backend regression | 110 passed, 8 skipped, 2 deselected |
| Ruff | Passed |
| Cached/offline real Jina | 2 passed; fixture ranking and API search/source/restart |
| Frontend tests | 9 passed |
| Production frontend build | Passed, including TypeScript checking |

Frontend tests cover version/identifier encoding, stale-version errors, escaped
diagnostic paths/symbols, unavailable versus clean reports, incomplete/capped
attempt totals, and inclusive result/preview rendering. They use client mocks and
server rendering, not a browser. API/storage/architecture/setup docs, frontend
types, task reports, and [ROADMAP.md](../../ROADMAP.md) were updated together.

## Remaining acceptance gates and continuation

No Phase 4 feature tasks remain. Eight checks are skipped because native Windows
does not provide the production scanner's POSIX APIs: five existing integration
checks plus three new report/limit cases. Run the README backend suite and clean
setup on Linux/macOS or WSL before certifying supported-platform behavior. The
existing CI matrix includes Ubuntu, but no remote CI result is claimed here.

The user will perform browser acceptance after all goal features are implemented.
Visual layout, interactions, and frontend effect races have not been certified in
a browser. The pre-existing Starlette/httpx deprecation warning remains. Scanner
exclusions are name-based, reports are omission summaries rather than exhaustive
linting, and source-byte budgets are not model-token guarantees.

Next planned feature increment: **Phase 5 — public Git imports**, using the same
completed-snapshot/source/report boundaries. BM25, hybrid retrieval, evaluation,
optional explanations, and final integration/delivery remain later phases.
