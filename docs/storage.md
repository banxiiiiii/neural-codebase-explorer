# Persistent storage

The backend uses SQLite metadata and Qdrant local disk storage. No database server,
Docker container, embedding API key, or model download is required for the offline
backend. Local Qdrant is intended for this bounded single-process application.

## Configuration and layout

`NCE_DATA_DIR` defaults to `.local/data/` under the checkout. `Settings.data_dir`
uses the same default; tests always supply a unique temporary directory explicitly.
The application creates storage on startup. `.local/` is excluded from Git.

```text
.local/data/
  metadata.sqlite3          # repositories, versions, files, chunks, jobs, reports, settings
  metadata.sqlite3-wal      # present while SQLite WAL is in use
  metadata.sqlite3-shm
  vectors/
    .lock                   # exclusive application ownership
    nce_<repo-version-hash>/ # independent Qdrant local store for one immutable version
      meta.json
      collection/chunks/...
```

Set an absolute `NCE_DATA_DIR` before starting Uvicorn to choose a different location.
One data directory belongs to one absolute configured workspace. Changing workspace
roots requires a new data directory and reindexing; moving an existing store to a
different workspace root has no migration tool yet. Keep storage as application
state, separate from imported repositories.

Only one backend process may own a directory. Do not run Uvicorn with multiple
workers. A second owner receives a startup error rather than concurrently editing
the same Qdrant files. Schema version 2 is recorded using SQLite `user_version`.
Version 1 upgrades additively by creating `version_diagnostics` and `job_diagnostics`;
existing source, chunks, vectors, and jobs remain intact. Old records have unavailable
diagnostics until reindexing. Workspace ownership is checked before migrating a
recognized existing store. Unrecognized schema versions fail startup instead of
being rewritten.

## Publication sequence

1. Persist repository metadata and a queued job in one SQLite transaction.
2. Capture allowed source, derive a revision, parse chunks, and encode documents.
   Job progress and available scan/parser reports are persisted. An unchanged
   active version reuses its captured files/chunks/vectors/parser report and still
   records a new completed job with that attempt's current scanner report.
3. Create a candidate Qdrant store in its own repository/version directory. Points
   carry repository ID, index version, and chunk ID. Write all normalized vectors
   and close Qdrant before publication.
4. In one SQLite transaction, save version configuration, captured files, chunks,
   snapshot diagnostics, the repository's active pointer, and the completed job.
5. Publish the matching in-memory snapshot under the worker lock. Existing readers
   keep their previous immutable snapshot for their operation.
6. Remove obsolete metadata and unreferenced vector directories. Cleanup failure
   does not undo a committed job; startup retries cleanup.

SQLite uses WAL, foreign keys, and FULL synchronous mode. Source text and chunk
records use the existing Pydantic serialization and preserve one-based inclusive
ranges. Complete embedding and chunking configuration travels with each version.

`version_diagnostics` belongs to the immutable completed version. It is inserted
only with a new publication and restored into `Snapshot`; cached reuse does not
rewrite it. `job_diagnostics` belongs to a retained attempt and is updated after
scan/parse, before embedding or publication. Its nullable `index_version` identifies
a candidate, even when that candidate never becomes active. Failed attempts and
startup job recovery retain whatever reports were saved; no report is synthesized
from the live worktree. Parser details from failed attempts can be partial.

Each scanner/parser report holds at most 100 records, counts beyond that cap, and
availability/cap metadata. Reports copy paths and bounded symbol hints, not source
excerpts or exception text. Records and aggregates are JSON-validated through the
shared diagnostic schema when restored. See [API contract](api-contract.md) for
codes and the distinction between unavailable and clean reports.

The Qdrant stores are isolated because local-mode catalog JSON is not written as a
cross-store transaction. Interrupting a candidate's catalog cannot overwrite another
version's catalog. Each operation explicitly closes its client before directory
cleanup, avoiding collection file-handle problems on Windows. Cleanup only removes
managed hash-named directories after validating their resolved absolute paths stay
under the configured vector root and are not aliases.

## Startup and failure recovery

On startup, nonterminal jobs become failed jobs with a retry message. They are not
automatically resumed. The backend removes unreferenced candidates/obsolete versions
and reconstructs active indexes from saved chunks and vectors. This does not scan
the worktree or re-encode documents. Failed cleanup is logged and retried later;
active data is validated even when garbage collection cannot finish.

| Failure boundary | Recovery behavior |
| --- | --- |
| Before vector staging | Old active snapshot retained; unfinished job becomes failed |
| During/after candidate vector staging | Candidate remains unpublished; restart removes it |
| Candidate Qdrant catalog truncated | Unreferenced candidate directory is removed without parsing it |
| SQLite publication transaction fails | Files/chunks/snapshot report/pointer/job completion roll back; old snapshot remains; attempt report retained |
| After SQLite commit, before memory publication | Restart restores the committed new snapshot and completed job |
| Obsolete-version cleanup fails | New snapshot stays successful; cleanup retried later |
| Active vectors/metadata missing or invalid | Startup fails; no partial index is served |

These behaviors are tested with actual SQLite/Qdrant and abrupt child-process exits.
They do not establish guarantees against hardware failure, arbitrary disk corruption,
or filesystem durability beyond what the storage engines provide.

Source previews always use captured files. Dense/hybrid search refuses a saved index if its
embedding configuration differs from the current backend, even when dimensions
match. Reimport to build a compatible version. Source previews remain accessible
until that version is replaced; stale source requests then return HTTP 409.

## Retention, queries, and backup

Public GitHub imports use the same publication and recovery transactions. Stored
repositories keep the canonical remote source and actual Git commit SHA; versions
include commit, captured manifest, and chunking/embedding configuration. Temporary
remote capture lives in an ignored workspace `.nce-git-*` folder and is removed
after normal scanning/handled errors. It is not part of a backup or restored index.
Restart needs no GitHub access. A failed remote reimport cannot replace the old
completed source, vectors, or reports. Hard termination can leave staging folders;
see [public import operations](public-git-imports.md) for cleanup limitations.

The current limits remain eight repositories, 500 Python files / 4 MiB source /
2,000 chunks per repository, and 32 retained jobs. Those repository/job limits now
apply across restarts. Keep only the active completed version per repository;
failed candidates and obsolete completed versions are garbage-collected. There
is no repository deletion or historical-index browsing API in this phase.
Foreign-key cascades remove version diagnostics with obsolete versions and job
diagnostics with evicted jobs. Retained failed/completed attempt reports do not
pin a version or its vectors. Historical jobs can retain reports for versions that
are no longer available through source/snapshot endpoints.

Qdrant is the durable vector store. Dense ranking remains the existing exact
in-memory cosine implementation to preserve ranking/tie behavior within these
small limits. Startup validates and restores already-normalized float32 vectors
without changing their stored values. This phase does not add ANN/server mode or
claim production-scale retrieval performance.

BM25 lexical indexes are rebuilt deterministically from each snapshot's saved
chunks and `embedding_text` when constructing/restoring `Snapshot`. No worktree,
network, or embedding calls are involved. The in-memory lexical index is published
with the same snapshot reference as captured source and dense vectors; no second
disk index or activation transaction is needed. SQLite schema remains version 2.
Existing snapshots gain lexical search without reimport or changed chunk IDs.
Lexical queries remain usable with changed encoder settings, although startup
still validates the complete persisted dense/vector store and indexing still
builds dense vectors. See [lexical policy](lexical-search.md) for version/score semantics.

Hybrid RRF is a query-time policy over those same restored vectors/chunks and
rebuilt lexical postings. It stores no additional index or active pointer. Each
request retains one completed snapshot, including when another index publishes
during query encoding. Candidate-window/RRF configuration changes apply after
server restart without changing source versions or re-embedding; reproducible
evaluations must record this configuration and the fusion policy version. Existing
failed-reindex, stale-preview, and recovery guarantees apply to all three modes.

Stop the backend before backing up or copying the entire data directory. Metadata
and vector directories belong together; copying only the SQLite file is not a
complete backup. Restore against the same workspace identity/configuration. To
start fresh without deleting existing state, select a new `NCE_DATA_DIR`.

Run the automated checks in README.md. The dedicated persistence tests are:

```sh
cd backend
python -m pytest tests/test_persistence.py -v
python -m pytest tests/test_reporting.py tests/test_ingestion_flow.py -v
python -m pytest tests/test_lexical.py -v
```

Manual browser acceptance remains deferred to the user after goal features are
implemented. Production source scanning on POSIX remains a separate verification
gate from these portable storage tests.
