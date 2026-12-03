# Task 4.5 — Parser diagnostics

Date: 2026-11-28  
State: Verified complete for internal parser reporting. Stop here; task 4.6 is next.

## Focus and implementation

Report recoverable parser errors and actual indexing omissions while preserving
valid chunks. Only task 4.5 was implemented; scanner, storage, and UI reporting
remain separate work.

Added `ingestion/diagnostics.py` with typed, JSON-serializable `ParserDiagnostic`
and `ParserReport` models plus a `DiagnosticCollector`. A report retains at most
100 records, aggregates counts even after reaching the record limit, and marks
`truncated` when records were dropped. Custom limits from zero to 100 support
counts-only or smaller reports. Counts are copied when producing a report.

Each record contains a code, relative file path, one-based inclusive source range,
fixed message, and optional symbol hint capped at 160 characters. Source excerpts,
literal values, embedding text, and model output are not copied into findings.

| Code | Meaning |
| --- | --- |
| `syntax_error` | Outermost Tree-sitter error/recovery region |
| `missing_syntax` | Missing parser token, including anonymous punctuation |
| `definition_omitted` | Recognized invalid/unnamed function, method, or class omitted |
| `module_statement_omitted` | Top-level statement overlapping invalid syntax omitted |
| `line_omitted` | Index-eligible physical line exceeds the source byte budget |

The chunker takes an optional collector. Iterative error traversal collapses nested
ERROR nodes into their outer recovery region while still checking missing tokens.
Missing-token positions are clamped to actual physical lines, including EOF/CRLF.
Definition traversal reports skipped nodes but continues recovering valid methods
from invalid classes. Module reporting explains conservatively omitted regions
when parser recovery absorbs otherwise plausible following code.

Oversized lines are counted once per file across eligible ranges, even when the
same line belongs to both class and method chunks. Ordinary comments and regions
already excluded by syntax errors are not misreported as byte-budget omissions.
Chunk output and embedding text are identical with or without a collector for the
same input/version arguments.

The worker uses one collector across all files in a newly parsed job and logs only
job ID, counts, retained-record count, and truncation status. Recoverable findings
do not fail indexing or populate `IndexJob.error`. Chunking version is now
`python-definitions-v6-diagnostics`, so explicit reimport upgrades older snapshots
and invokes the current parser/reporting path.

## Module boundaries and use

- `diagnostics.py` owns records, fixed messages, counting, and bounded collection.
- `chunker.py` owns AST interpretation and omission classification; splitting and
  embedding-context modules remain independent of reporting.
- The worker owns job-wide aggregation and safe summary logging.
- Storage and HTTP contracts are unchanged. No frontend type changes are needed.

Python callers consume the generator before reading the report:

```python
collector = DiagnosticCollector()
chunks = list(chunk_python(source, file_path=path, repo_id=repo_id,
                           index_version=version, commit_sha=revision,
                           diagnostics=collector))
report = collector.report()
```

## Verification

| Check | Actual result |
| --- | --- |
| Parser diagnostics tests | 10 passed |
| `python -m pytest -m 'not pretrained'` | 82 passed, 5 POSIX skips, 2 deselected |
| `ruff check .` | Passed |
| Cached/offline pretrained suite | 2 passed, 87 deselected |
| `npm test` | 5 passed |
| `npm run build` | Passed, including TypeScript checking |

Tests cover recovered valid methods/functions, omitted invalid classes/methods,
missing anonymous punctuation, CRLF/Unicode positions, conservative module error
regions, deduplicated oversized-line reporting, cross-file caps and total counts,
JSON round trips, counts-only mode, clean/empty files, and bounded symbol hints.
They verify diagnostics leave chunks unchanged and do not copy source literals.

The indexing/API test confirms a malformed definition generates a safe summary
while valid code remains searchable, the job completes with null error, and source
text is absent from logs. Existing persistence/reindex tests and cached real Jina
retrieval/restart tests also pass without new model downloads.

## Limits and continuation

Counts describe parser recovery regions, missing tokens, and omission events—not
an exhaustive CPython validation or lint result. Error and omission records may
overlap. Only recognized malformed definitions receive a definition-specific code;
unrecognized syntax remains an error/module region. Records are deterministic in
collection order, not globally sorted by source line. `truncated` refers to the
record cap, separately from `line_omitted` source omissions.

Reports are currently available to Python callers and summarized in logs. They
are not persisted, returned by HTTP, or regenerated when an unchanged published
snapshot is reused. Five POSIX scanner checks remain pending; browser acceptance
stays deferred. The existing Starlette/httpx warning remains.

Next: **4.6 — Scanner diagnostics and reporting**. Combine scanner findings with
these parser reports, persist them with the matching job/completed snapshot, and
restore them for cached/restarted indexes. Update storage migration, API docs, and
frontend types together. Handle historical snapshots with no saved diagnostics
explicitly; never substitute a live-worktree report for an indexed snapshot.
See [ROADMAP.md](../../ROADMAP.md).
