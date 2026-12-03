# Phase 1 — Baseline verification

Date: 2026-11-29  
Owner: Codex  
State: Implemented; production POSIX verification pending; user browser acceptance
deferred to final delivery.

## Focus

Establish an honest, reproducible baseline for the existing Section 14 slice:
import a Python fixture, index it, search it, and open the correct source range.
Verify validation and indexing failure behavior before adding later features.
Keep file capture, parsing, embeddings, retrieval, and orchestration independently
testable. This phase does not implement persistence, Git imports, hybrid retrieval,
or pretrained-model evaluation.

## Environment and initial findings

The available host runs Windows with Python 3.13.17 and Node 24.22.3. WSL is not
installed. The existing backend `.venv` originated on Linux, and the existing
frontend `node_modules` contained Linux native binaries. Those environments could
not be reused on Windows.

Created an isolated Python environment in `.local/phase1-backend`, installed the
declared `backend[dev]` dependencies, and bootstrapped npm 10.9.2 under `.local/`.
Reinstalled the frontend from its lockfile to obtain the correct native bindings.
These local tools and caches are ignored by Git. No pretrained weights were
downloaded, and no system-wide runtime installation was performed.

The first full backend run produced 4 passes and 3 failures: production scanning
called POSIX-only APIs, and the scanner's symlink fixture required privileges not
available on native Windows. This is a platform limitation, not evidence of a
working production import flow. Frontend tests and TypeScript checks passed;
the first production build required reinstalling native dependencies.

## Implementation

### Scanner interface and composition

Added `SourceScanner`, a callable interface in `file_scanner.py`:

```python
Callable[[Path, Path], dict[str, str]]
```

The arguments are the allowed workspace and resolved repository paths. The result
maps repository-relative paths to captured source text. `IndexingWorker` accepts
this dependency through a keyword argument; `create_app` forwards it at application
composition time. Both default to the existing production `scan_python` function.

This separates worker/API behavior from operating-system file capture without
introducing an alternate production scanner. The interface is internal Python
configuration, not an HTTP request option. Path resolution still happens before
the scanner is invoked.

### Explicit platform behavior

Production `scan_python` now raises an actionable `ImportProblem` on native
Windows, explaining that Linux/macOS or WSL is required. The worker exposes that
message through the existing failed-job contract instead of a generic embedding
configuration error. The POSIX descriptor-based protections are retained.

Native Windows production scanning remains a separate, deferred increment. It
must not be implemented by silently falling back to weaker file reads.

### Verification coverage

API indexing tests run with two explicit scanner variants:

- `captured`: a test-only adapter reading controlled fixture files. It verifies
  parsing, encoding, ranking, jobs, snapshot activation, and HTTP behavior across
  platforms. It is not a secure scanner and is never selected by production.
- `production`: the real POSIX scanner. Its integration cases skip on Windows and
  remain enabled on Linux/macOS.

Expanded coverage includes empty repositories without unnecessary embedding calls,
blank import validation, and actionable scanner failures without index activation.
Existing tests continue to verify repeated imports, repository isolation, exact
fixture source locations, stale-version rejection, and retention of the old index
after failed reindexing. A native Windows test verifies the platform error.

The frontend tests verify request/version handling, escaped snippets, and inclusive
line highlighting. They are not a browser-level test of the complete application.

### Dependency baseline

The initial npm audit reported high-severity findings in Vite and source-map-js.
Updated Vite from 8.3.0 to the patched 8.3.3 release and refreshed source-map-js
within the existing dependency range. The updated lockfile reports zero
vulnerabilities in npm's audit response. No application feature or HTTP schema
change was needed for these updates.

### Continuous integration and project instructions

The backend CI job now has Ubuntu and Windows variants. Ubuntu runs production
scanner integration tests; Windows exercises the independent modules and explicit
unsupported-platform behavior. Jobs have bounded time limits. The workflow has
been edited locally; no remote CI result is claimed.

Updated AGENTS.md to require a report for every phase and cohesive modules with
explicit interfaces. README documents environment portability and native Windows
limits. Architecture documentation records the scanner injection boundary.

## Module responsibilities

| Module | Owns | Interface / independent verification |
| --- | --- | --- |
| `ingestion/file_scanner.py` | Workspace validation and safe source capture | `SourceScanner`; real scanner tested on POSIX |
| `ingestion/chunker.py` | Tree-sitter definitions, IDs, source ranges | Source text + metadata → chunks; fixture tests |
| `ml/embedding_service.py` | Document/query vector generation | Existing injected `Embedder`; offline tests |
| `retrieval/dense.py` | Vector validation, normalization, ranking | Chunks + vectors → ranked results |
| `workers/indexing_worker.py` | Jobs and complete snapshot publication | Injected scanner/encoder; failure and snapshot tests |
| `main.py` and `schemas/` | Composition, HTTP validation, serialization | FastAPI TestClient; shared API contract |
| `frontend/src/api.ts` | Typed HTTP requests and error handling | Mocked fetch tests |
| `frontend/src/results.tsx` | Snippet/source rendering and line highlighting | Rendered markup tests |
| `frontend/src/main.tsx` | User workflow and UI state | Browser acceptance still pending |

## Verification results

Commands below use the isolated Python executable or local npm on PATH. The
working directories and command intent match README.md.

| Directory | Command | Actual result |
| --- | --- | --- |
| Project root | `python -m venv .local/phase1-backend` and isolated `python -m pip install -e './backend[dev]'` | Passed; native Windows development dependencies installed |
| `frontend/` | `npm ci --offline --no-audit --cache ../.local/npm-cache` | Passed from updated lockfile using previously downloaded packages |
| `backend/` | `python -m pytest -m 'not pretrained' -o faulthandler_timeout=15` | 9 passed, 4 skipped, 1 deselected; one dependency deprecation warning |
| `backend/` | `python -m ruff check .` | Passed |
| `frontend/` | `npm test` | 3 passed |
| `frontend/` | `npm run build` | Passed, including TypeScript checking |
| `frontend/` | `npm update source-map-js` audit summary | Zero vulnerabilities reported |

The four skipped tests are the production scanner's safety/filtering test and
production-scanner variants of snapshot navigation, failed reindexing, and empty
repository indexing. The pretrained test was intentionally deselected.

Backend TestClient runs required execution outside the sandbox because Windows
asyncio socket setup stalled inside it. Hung diagnostic processes were stopped.
This does not change application runtime behavior. The newly resolved backend
dependencies emit a Starlette/httpx deprecation warning; tests still pass.

## Acceptance and remaining work

- [x] Available-platform unit/API checks, lint, frontend tests, and build pass.
- [x] Fixture-backed API verification finds `normalize_inputs` at `forecast.py:1–5`.
- [x] Empty inputs/repositories, invalid paths, repeated imports, scan failures,
  and failed reindex behavior have automated coverage.
- [x] Explicit module boundaries and per-phase reporting instructions are recorded.
- [x] Supported environment and Windows limitations are documented.
- [ ] Follow setup in a clean Linux/macOS environment or configured WSL distro.
- [ ] Run production scanner integrations there and record the actual output.
- [ ] Deferred to final delivery, owned by the user: run the real frontend/backend
  together and perform the browser demo:
  index `sample_python_repo`, search the prefilled query, open source, and verify
  lines 1–5 are highlighted. Also check visible loading/error states.
- [ ] Review the remote Ubuntu/Windows CI results when this increment is submitted.

On 2026-11-29, the user deferred manual browser acceptance until goal features are
implemented and will perform it then. Feature increments may continue without
waiting for this browser check. Supported-platform verification remains pending:
no POSIX environment was available in this session, and fixture adapters do not
verify production scanner protections. No deferred/skipped check is marked passed.
