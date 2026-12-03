# Phase 5 — Public GitHub imports

Date: 2026-11-29  
Owner: Codex  
State: Implemented; portable automated and live anonymous acquisition checks pass.
Production POSIX archive-to-scanner verification and user browser acceptance remain
pending. Phase 6 has not started.

## Focus and resulting behavior

Import public Python repositories at exact Git commits while reusing the modular
snapshot pipeline from Phases 3–4. GitHub is the initial supported host, as permitted
by the proposal's known-host simplification. The UI now selects local folders or
public GitHub HTTPS repositories and offers commit-pinned external source links.
Existing Section 6 wire fields and one-based inclusive ranges are unchanged.

The implementation acquires a commit archive rather than invoking a Git clone.
This provides the required read-only source without working-copy hooks, credential
helpers, checkout filters, or subprocess execution. `CLONING` denotes remote
acquisition and validation; no Git binary is required.

## Implementation and module boundaries

| Module | Responsibility |
| --- | --- |
| `ingestion/github_url.py` | Validate GitHub-only HTTPS URLs; canonical owner/repo identity; reject credentials/ports/refs/unsupported hosts |
| `ingestion/remote_http.py` | Anonymous certificate-verified HTTPS, checked public DNS addresses, numeric connection pinning with original TLS hostname, deadline/body limits, safe status errors |
| `ingestion/git_manager.py` | Injectable `GitImporter.prepare` context; default-branch SHA resolution, exact-commit archive/tree acquisition, safe materialization, Python Git blob validation, cleanup |
| `ingestion/diagnostics.py` | Merge archive link/special omissions with scanner findings while preserving the 100-record cap and full counts |
| `workers/indexing_worker.py` | Local/remote dispatch, `CLONING` progress, scanning, revision/version identity, reuse, existing publication/failure behavior |
| `main.py` | Accept both existing source types; inject importer for controlled tests |
| `frontend/src/imports.tsx` | Controlled import type/input/progress entry form |
| `frontend/src/source-links.ts`, `results.tsx` | Validate/link GitHub result metadata using the result commit, encoded path, and inclusive line anchor |
| `frontend/src/api.ts`, `main.tsx` | Submit existing local/public contract, keep separate input values, connect results/import lifecycle |

URL validation occurs before enqueue and network access. Pending requests for the
same normalized URL share a job. HEAD resolves once to a full SHA; the archive
redirect is restricted to that same repository/SHA on codeload, and metadata uses
the fixed commit. Every materialized Python file must match its regular Git blob
ID. Transformed archive Python or incomplete tree metadata fails rather than
creating inaccurate commit/line references.

The transport does not consult proxy credentials/environment proxy settings and
does not automatically follow redirects. DNS answers must all be public, including
checks for special/multicast/tunneled-private address forms. Sockets connect to a
validated numeric address with verified original-host TLS. DNS waiting is bounded;
a daemon OS resolver may finish later. A socket shutdown timer bounds slow network
headers/bodies. Local archive/verification work checks the shared deadline between
bounded operations.

Default budgets are 60 seconds acquisition, 128 commit-response bytes, 32 MiB
compressed archive, 64 MiB expanded tar stream, 4 MiB recursive tree metadata,
10,000 archive/tree entries, and 32 relative path components. Existing source and
chunk caps still apply. Archive paths cannot traverse or alias outside staging.
Regular files are written manually without restoring owner/permission metadata;
links/hardlinks and special/sparse files are skipped and reported. No imported
Python, shell scripts, hooks, submodules, builds, or package configuration run.

Capture lives inside a private, ignored `.nce-git-*` workspace folder. The existing
POSIX scanner reads it while the importer context is open. Normal capture/handled
failures remove staging before parsing/index publication. Public snapshots record
the real Git SHA; their versions include commit, captured manifest, and existing
chunking/embedding configuration. Local revision/version behavior remains intact.
The completed snapshot still publishes atomically with source/chunks/reports.
Unchanged public versions reuse vectors; a newer commit publishes a new version.
Failures preserve the old completed index. Restart needs no network or re-embedding.

The frontend's external link uses the hit commit even when repository metadata
has advanced. Internal source previews retain version guards. No API field or
SQLite schema migration was needed. API docs, frontend types, README, architecture,
storage notes, ignore rules, and [roadmap](../../ROADMAP.md) were updated together.
See [public import operations](../public-git-imports.md) for usage and limits.

## Verification

Executed on native Windows with Python 3.13.17 in `.local/phase1-backend`, existing
frontend dependencies, and `.local/bin` npm shim. Backend TestClient checks used
the required loopback socket access outside the restricted sandbox.

| Check | Actual outcome |
| --- | --- |
| `python -m pytest -m 'not pretrained' -q -o faulthandler_timeout=20` | 182 passed, 11 skipped, 2 deselected |
| `python -m ruff check .` | Passed |
| `NCE_TEST_PUBLIC_GIT=1 python -m pytest -m public_git` | 2 passed, live anonymous GitHub commit/archive/tree and cleanup |
| Cached/offline pretrained suite | 2 passed, no model downloads |
| `npm test` | 13 passed |
| `npm run build` | Passed, including TypeScript checking |

The normal backend command skips nine POSIX-dependent checks and two separate
opt-in network cases. Both live cases were explicitly enabled and passed: a tiny
`octocat/Hello-World` archive and the Python repository `pallets/itsdangerous`,
including its actual Python blob validation. All capture used temporary storage;
no downloaded source was executed or committed. The first live attempt exposed an incorrect
archive API Accept header (415). It was corrected to the documented JSON media
type, asserted by a fixture test, and the complete live path subsequently passed.

`test_git_import.py` adds original in-memory archives, an injected HTTP transport,
and real temporary materialization/SQLite/Qdrant. Coverage includes URL identity
and rejection; private/mixed DNS answers; resolver and stalled-body deadlines;
numeric address versus TLS hostname; status/redirect restrictions; archive byte,
entry/depth/path/duplicate/corruption handling; cleanup; invalid SHA/tree and blob
mismatch; clone progress/pending deduplication; HTTP search/source/report revisions;
cached/repeated/new-commit imports; failed reimport; and offline restart.

The parameterized API test includes the production POSIX scanner and a separate
controlled-capture adapter. Only the controlled variant ran on Windows. Ordinary
tests do not download code or model weights. Existing model cache settings were
used with `HF_HUB_OFFLINE=1`, `NCE_TEST_PRETRAINED=1`, and `OMP_NUM_THREADS=4` for
the two real Jina regression checks.

Frontend tests cover both import payload types and rendered controls, disabled
states, source link encoding/ranges, result-commit pinning despite newer repository
metadata, and rejection of unsafe/local external links. Existing diagnostics and
source-preview tests remain passing. Frontend checks use mocks/server rendering,
not a browser.

## Remaining acceptance and limits

No Phase 5 implementation checklist items remain. Run the production scanner/API
suite on Linux/macOS or WSL and complete the deferred user browser acceptance
before certifying the whole application. No remote CI outcome is claimed. The
existing Starlette/httpx deprecation warning remains.

Only public GitHub default branches are supported. Private/authenticated imports,
other hosts, custom refs, submodule fetching, and proxy configuration remain outside
this increment. Archives may omit files via provider export rules. Python archives
that differ from Git blob contents are rejected; use local import instead.
Anonymous API rate limiting is reported as a retryable failure. Large repositories
can hit archive/tree budgets even if their accepted Python would be small.

Handled failures clean staging, but a hard termination can leave ignored workspace
staging folders. They are never activated or restored, and local import validation
rejects them. Automatic staging-orphan cleanup remains future hardening; operations
documentation describes manual cleanup with the backend stopped.

Next planned feature increment: **Phase 6 — BM25 lexical retrieval** over the same
stored chunks, source versions, and shared result-grouping policy.
