# Phase 3 — Persistent storage

Date: 2026-11-29  
Owner: Codex  
State: Verified complete for portable SQLite/Qdrant persistence and recovery.

## Focus

Preserve repositories, completed indexes, captured source, embedding/chunking
configuration, and jobs across backend restarts. Interrupted indexing must never
publish a partial snapshot or destroy the previous completed version. Keep storage
implementations separate from ingestion, embeddings, retrieval, and HTTP handling.

This phase adds persistence to the existing local Python/dense-search workflow.
It does not implement Git import, new chunking modes, lexical/hybrid retrieval,
remote Qdrant services, historical-index browsing, or manual browser acceptance.

## Implementation

### SQLite metadata

Added `backend/app/storage/sqlite.py`. SQLite schema version 1 contains:

| Table | Stored information |
| --- | --- |
| `settings` | Owning absolute workspace identity |
| `repositories` | Existing repository schema, active-version pointer, creation time |
| `versions` | Source revision, complete embedding configuration, chunking version |
| `files` | Captured source text by repository/version/relative path |
| `chunks` | Ordered serialized Section 6 code chunks, preserving source ranges |
| `jobs` | Ordered job history, state, progress, errors, creation time |

WAL mode, foreign keys, FULL synchronous mode, bound SQL parameters, and a
connection lock support the controlled worker and API lifecycle. Startup checks
the schema version and workspace owner. Unknown versions or workspace mismatches
are rejected. Repository/version/file/chunk records use the existing contracts;
internal storage timestamps do not add HTTP response fields.

Enqueue persists the repository and job together before accepting work. Each
progress transition is saved. Publication inserts the complete version/files/chunks,
switches the repository pointer, and completes the job in one SQLite transaction.
The storage boundary checks that publication metadata describes the same completed
snapshot. Failed transactions roll back all these changes.

### Local Qdrant vectors

Added `backend/app/storage/vectors.py`, implementing an explicit `VectorStore`
protocol for write, restore, discard, retention, and close operations.

Each immutable repository/version has a separate hash-named Qdrant local directory
with a `chunks` collection. Points use deterministic UUIDs derived from chunk IDs
and payload fields for repository, version, and full chunk ID. Restore filters by
repository/version and checks the expected dimension, count, and chunk identities.

Vectors are normalized before storage. DOT storage distance preserves float32
values without a second storage-side normalization; application query ranking
continues to calculate cosine similarity from normalized vectors. The new
`DenseIndex.restore` validates finite, correctly dimensioned unit/zero vectors
without changing their persisted values, preserving exact scores across restarts.

Version-specific directories isolate Qdrant's local JSON catalogs: a candidate
catalog interrupted midway through a write cannot damage an active version's
catalog. Clients explicitly close after each operation, releasing their SQLite
handles before deletion. This also avoids the Windows collection cleanup issue
observed during initial integration. The final adapter uses Qdrant's public client
API; it does not rely on a private collection-close workaround.

A root file lock enforces one backend owner. Cleanup only removes recognized
version directories after checking their resolved absolute targets remain under
the vector root and do not follow aliases. Local Qdrant requires no Docker or
external database process. Added `qdrant-client==1.16.2` and `portalocker>=2.7,<4`
as declared runtime dependencies.

### Snapshot coordination and worker lifecycle

Added `storage/models.py` for the shared frozen snapshot record and
`storage/store.py` for staging, restoration, and garbage collection. The order is:

1. Build a complete candidate in memory from captured source.
2. Persist candidate vectors and close their Qdrant client.
3. Commit SQLite version metadata, captured files/chunks, active pointer, and job.
4. Swap the matching in-memory snapshot while holding the worker state lock.
5. Remove unreferenced metadata and vectors; log/retry cleanup failures later.

SQLite is the publication authority. There is no distributed transaction between
SQLite and Qdrant. Candidate vectors written before a failed/uncommitted metadata
transaction remain unpublished and are safe to remove. Startup also removes
abandoned candidates without opening their possibly incomplete Qdrant catalogs.

The worker restores repositories, retained jobs, and active snapshots on startup.
Nonterminal jobs become `FAILED` with a restart/retry message. They do not silently
resume or remain stuck queued. Restore does not scan the worktree or encode
documents. Reimporting the same captured source/configuration reuses the existing
snapshot and vectors while recording a new successful job.

Old published snapshots remain readable during replacement indexing and after
failure. An in-flight query holds its own immutable snapshot. Cleanup failures
after commit cannot turn a completed job into a failed job; startup validates and
serves active data even when unreferenced garbage cannot yet be collected.

### Configuration and API integration

Added `Settings.data_dir` and `NCE_DATA_DIR`, defaulting to this checkout's ignored
`.local/data/`. Both direct settings and environment-created settings are persistent;
all tests now select their own temporary directory explicitly. App shutdown waits
for the worker before closing metadata and releasing the storage lock. Failed
startup also releases acquired resources.

Search returns HTTP 409 when the selected encoder differs from a saved index,
including same-dimension revisions/prompts. Reindexing creates a compatible version;
captured source remains readable while the old version is active. Failed enqueue
transactions return a safe HTTP 503 and leave no new repository/job in memory.

Updated README, `.env.example`, architecture/API docs, and TypeScript interface
comments together. Added frontend client tests for storage rejection and required
reindex errors. Response fields, existing source-version handling, and one-based
inclusive source ranges remain unchanged.

## Module boundaries

| Module | Owns | Depends on |
| --- | --- | --- |
| `storage/models.py` | Shared snapshot record | Embedding configuration and dense-index types |
| `storage/sqlite.py` | Metadata schema, transactions, job recovery, retention | SQLite and existing schemas |
| `storage/vectors.py` | Durable vectors, identity filtering, file lifecycle/lock | Replaceable `VectorStore`; Qdrant local implementation |
| `storage/store.py` | Stage/restore/cleanup coordination | Metadata and vector interfaces |
| `workers/indexing_worker.py` | Pipeline, progress, in-memory activation | Injected scanner, embedder, and snapshot store |
| `retrieval/dense.py` | Validated vector restoration and ranking | Chunks/vectors; no database client |
| `main.py` | Storage composition, lifecycle, HTTP error mapping | Settings, worker, existing schemas |
| `frontend/src/api.ts` | Typed transport and actionable server errors | Stable HTTP contracts |

Ingestion and model modules do not know about SQLite or Qdrant. Ranking does not
perform filesystem/database access. The vector adapter can be replaced without
rewriting metadata transactions or the parsing/model layers. Storage-fault tests
inject a vector implementation rather than adding production failure switches.

## Verification performed

Environment: Windows, Python 3.13.17, Node 24.22.3, SQLite from Python,
qdrant-client 1.16.2, portalocker 3.2.0. Real Jina checks reused the Phase 2 CPU
environment/cache with `HF_HUB_OFFLINE=1`; no additional model download was needed.

| Command / check | Actual result |
| --- | --- |
| Install updated declared backend development requirements | Passed |
| `python -m pip check` | No broken requirements |
| `python -m pytest tests/test_persistence.py -v` | 20 cases pass as part of final full suite |
| `python -m pytest -m 'not pretrained'` | 41 passed, 5 POSIX skips, 2 deselected |
| `NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained -v` | 2 passed, 46 deselected |
| `python -m ruff check .` | Passed |
| `npm test` | 5 passed |
| `npm run build` | Passed, including TypeScript checking |
| Git diff whitespace check | Passed |

The 20 persistence cases cover:

- Restart restoration of repository metadata, jobs, exact search results, and
  captured source without scanning or re-embedding.
- Unchanged-version reuse before and after restart.
- Empty completed indexes restored from disk.
- Real SQLite trigger failures during enqueue and publication, including rollback
  of candidate files/chunks and preservation of the previous active index.
- Real Qdrant write failures without partial activation.
- Abrupt child-process exits before staging, after staging, after truncating a
  candidate catalog, and after SQLite commit. No cleanup/finally handlers run in
  those child processes; restart restores only the committed version.
- Cleanup failures after success and during startup, followed by recovery.
- Repository/version isolation, foreign vector payload rejection, retention, and
  safe rejection of malformed restored vectors.
- Workspace ownership, exclusive-process locking, bounded persisted job history,
  and recovery of every nonterminal job state.
- Encoder configuration mismatch and successful replacement reindexing.
- Missing active vectors causing startup failure instead of partial service.

The cached Jina API test now restarts the app and requires identical index/version
and ranked results, with document encoding and scanning replaced by functions that
raise if invoked. It verifies actual 896-dimensional pretrained vector persistence,
in addition to the ordinary injected/offline tests.

The tool runtime reset interrupted one verification attempt; the final commands
were rerun and their outcomes observed. The five POSIX-only scanner checks remain
separately pending from Phase 1; portable persistence checks use controlled source
capture. A pre-existing Starlette/httpx deprecation warning remains. No remote CI
result or browser result is claimed.

## Acceptance and limitations

- [x] Repositories, jobs, source, chunks, configuration, and vectors survive restart.
- [x] Search and source preview use the same completed captured version after restart.
- [x] Interrupted jobs recover explicitly; partial candidates never become active.
- [x] Failed writes/publication preserve the prior completed snapshot.
- [x] Obsolete/failed versions have bounded cleanup and retry behavior.
- [x] Module interfaces, configuration, operational behavior, and API errors documented.
- [x] Required backend/frontend checks and real-model restart test pass.

Storage remains local, single-process, and bounded to eight repositories and
32 retained jobs. Search is still exact in-memory cosine ranking restored from
Qdrant, not a remote/ANN service. There is no repository deletion API, automatic job
resume, historical snapshot browser, or cross-workspace migration utility yet.
Keep only active completed versions; back up both metadata and vectors while the
backend is stopped. Process-crash tests do not establish hardware/power-loss or
arbitrary disk-corruption guarantees beyond the storage engines.

Manual browser acceptance remains deferred to the user. POSIX production scanning
still needs verification in Linux/macOS/WSL; these limits do not invalidate the
portable storage acceptance checks. Next increment: Phase 4, complete Python
ingestion and chunking.

Operational guide: [persistent storage](../storage.md). Upstream implementation
reference for local catalog behavior:
[Qdrant local client 1.16.2](https://github.com/qdrant/qdrant-client/blob/v1.16.2/qdrant_client/local/qdrant_local.py).
