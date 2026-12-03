# Phase 10 — Integration, hardening, and recovery

Date: 2026-11-29  
Owner: Codex  
State: Engineering implemented and available-platform automated checks pass.
Supported POSIX host/remote CI execution and user browser acceptance remain pending.
The live explanation-provider API/model check is explicitly scheduled in Phase 11
at the user's request; no live generative model was contacted.

## Focus and resulting behavior

Exercise the required search journey across imports, failures, concurrent indexing,
replacement, source navigation, and durable restart. Close concrete integrity and
frontend state gaps while keeping modules independently testable. Existing Section 6
schemas, one-based inclusive source ranges, storage schema 2, chunking version,
and retrieval algorithms remain unchanged.

Inspection found two correctness gaps: frontend query edits could leave an older
result visible, and restored chunks were checked for metadata identity without checking
that their text still matched saved source. The changes address those gaps, bound JSON
intake, and improve import recovery/source accessibility. They do not alter benchmark
labels or claim new retrieval quality.

## Implementation and module responsibilities

| Module | Focus and implementation |
| --- | --- |
| `backend/app/request_limits.py` | Standalone ASGI boundary counts actual `/api/` POST body bytes before parsing; rejects more than 65,536 bytes, misleading/missing-length overflows, and invalid/duplicate Content-Length. Replays only a bounded accepted body to routes. |
| `backend/app/main.py` | Installs the intake boundary; successful HTTP schemas and provider composition remain unchanged. |
| `backend/app/storage/validation.py` | Pure source/chunk agreement check: captured relative paths, unique IDs, repository/version/commit identity, inclusive bounds, exact original snippet text, and content hashes. Performs no path reads or execution. |
| `backend/app/storage/store.py` | Runs the shared integrity check before vector staging and during snapshot restoration. Inconsistent source fails before publication/startup serving. No storage migration needed. |
| `frontend/src/search-session.ts` | `SearchTransport` interface isolates async search/source coordination from React. A subscribable immutable state value plus request generations prevent older successes/errors and closed previews from reappearing. Records the submitted mode with each response. |
| `frontend/src/indexing.ts` | `monitorIndexJob` polls through an injected getter/wait, reports terminal states, and respects AbortSignal before/after requests and waits. Cancellation stops view updates, not backend jobs. |
| `frontend/src/main.tsx` | Composes the session via `useSyncExternalStore`, clears results when inputs change, retains accepted job IDs, supports status resume and repository refresh, and loads repositories independently of health display. Existing completed indexes stay selectable/searchable while indexing continues. |
| `frontend/src/source-preview.tsx` | Shared source loading/layout, labelled focus target, focus on loaded content, and Escape/close behavior. Callers restore focus to the originating control when it still exists. |
| `frontend/src/results.tsx` | Keyboard-focusable code region and accessible highlighted range labels; exact line highlighting retained. |
| `frontend/src/explanations.tsx` | Reuses the shared source preview/focus behavior for citations. Disabled generation and existing citation/version guards remain. |
| `frontend/src/api.ts` | Adds an optional polling AbortSignal; no successful response contract changes. Existing error handling displays intake errors. |
| `.github/workflows/ci.yml` | Existing Ubuntu/Windows backend and Ubuntu frontend checks discover new suites; explicit offline embeddings/disabled generation and strict pytest marker checks prevent accidental provider configuration in CI. |

Request/session ownership is independent of ranking, import jobs, and rendering.
Resetting a search invalidates callbacks but does not claim to cancel backend inference.
Aborting a poll stops requests/view delivery; a backend job can finish independently.
The UI retains a queued record immediately after import acceptance, so even failure
of the first status request still offers **Check indexing status**. After page reload,
**Refresh repositories** discovers completed indexes; active job recovery across page
reload is not persisted by the frontend.

## Integrated verification

`backend/tests/test_integration.py` runs the full API/storage journey with original
fixture source and an injected offline embedder. It has two explicit variants:
portable captured source and the actual production POSIX scanner. The journey:

1. Imports two isolated repositories, compares dense/BM25/hybrid, and opens exact
   version-pinned source. Top-level fixture code would create a marker if executed;
   no marker is created. Default explanations remain disabled.
2. Reimports unchanged source and verifies version reuse.
3. Blocks reindexing, verifies duplicate requests share one pending job, and serves
   all search modes from the previous completed source.
4. Fails that attempt with a source-limit diagnostic, retaining the old index and
   separate incomplete attempt report.
5. Retries successfully, activates replacement source, and rejects stale source and
   diagnostic versions with 409.
6. Restarts with document encoding/scanning forbidden and a deleted worktree file;
   all modes/source and retained failed-job state restore from durable storage.

Additional cases reject corrupted stored text/ranges/hashes/files/duplicate IDs/
relative paths before serving, preserve completed data when chunk/repository quotas
fail, enforce the inclusive POST limit, and reject streamed overflow despite missing
or false Content-Length. Existing restart/crash/vector/URL/path/security cases also pass.

Frontend `search-session.test.ts` tests out-of-order success/error delivery, reset
after edits, source version pinning, foreign/closed previews, stale-source recovery,
job completion/failure, polling cancellation during a pending request/wait, outages,
and resume of the same job. Rendering checks verify accessible labels/focus targets,
Escape instructions, escaped code, and inclusive highlights. These are controller/API
and markup checks; no automated or manual browser session was performed.

### Actual commands and outcomes

Environment: native Windows, Python 3.13.17 in `.local/phase1-backend`, existing local
Node/npm toolchain. TestClient checks ran with permitted loopback access. No new package,
OS component, model, key, or service was installed.

| Check | Outcome |
| --- | --- |
| `python -m pytest tests/test_integration.py -q -o faulthandler_timeout=20` | 15 passed, 1 production-POSIX variant skipped |
| `python -m pytest -m 'not pretrained' --strict-markers -q -o faulthandler_timeout=30` | 282 passed, 12 skipped, 2 deselected |
| `python -m ruff check .` | Passed |
| Cached `NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained -q -o faulthandler_timeout=30` | 2 passed, 294 deselected; `HF_HUB_OFFLINE=1`, existing `.local/models` cache, `OMP_NUM_THREADS=4` |
| `npm test` | 29 passed |
| `npm run build` | TypeScript and production build passed |
| Local Markdown links and Git whitespace check | Passed |
| `wsl --list --quiet` | WSL is not installed; no supported production-scanner run possible on this host |

The 12 ordinary skips are 10 production POSIX cases (including the new journey) and
2 opt-in live GitHub cases. The existing Starlette TestClient deprecation warning
remains. One intermediate frontend test compile failed after narrowing the shared
preview's input interface; its fixture was corrected and the final test suite passed.
The cached model checks exercise embedding/search/storage integration, not generative
explanations. Remote CI was configured, not executed or claimed successful here.

## Performance and scope decisions

Reviewed the saved Phase 8 timing evidence: 556-chunk warm core p50 retrieval is
about 0.36 ms lexical, 171.73 ms dense, and 170.66 ms hybrid. Query encoding dominates
the measured difference. HTTP/UI are outside those timings and relevance labels
remain provisional. No measured issue justifies a ranking/index rewrite in this
increment; no speedup is claimed. Added correctness guards and documented operational
limits in the [integration guide](../integration.md).

Reranking and fixed-size-vs-AST chunking ablations are explicitly deferred beyond the
current release. They do not block Phase 11. Keep tested ranking/model/chunk policies
stable until a separate measured experiment is authorized.

## Remaining limitations and Phase 11 handoff

- Run and record the supported Linux/macOS/WSL production-scanner journey, ordinary
  suite, and remote CI. This host has no WSL installation; portable fixture checks
  do not certify the production scanner or clean onboarding.
- User browser/keyboard acceptance remains deferred. Focus management, loading/error
  layout, responsive wrapping, polling resume, and simultaneous import/search need
  that actual interaction check. Automated controller/markup tests are narrower.
- Perform the live explanation-provider API/model check in Phase 11, as requested;
  keep generation disabled until explicitly configured. Quote validity does not
  establish semantic correctness. No human judgment or model output was fabricated.
- Human review of benchmark labels and explanation groundedness remains final
  acceptance; retrieval results stay provisional.
- Single local process, bounded small repositories, no authentication or arbitrary
  internet-hosting guarantee. Intake bytes do not cap connection count/slow clients.
  Native Windows scanning, chat history, hosted generation, cross-page pending-job
  persistence, and automatic storage repair remain outside this increment.

Next: **Phase 11 — final delivery and deferred acceptance**. See the updated
[roadmap](../../ROADMAP.md), [operations/acceptance guide](../integration.md), and
[API contract](../api-contract.md).
