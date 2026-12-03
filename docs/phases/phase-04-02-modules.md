# Task 4.2 — Module-level chunks

Date: 2026-11-28  
State: Verified complete. Stop at this checkpoint; task 4.3 is next.

## Focus and implementation

Capture searchable code outside direct function/class definitions without executing
it or changing existing symbol identities. Only task 4.2 was implemented.

The chunker parses once, collects existing definitions, and separately groups valid
top-level statements into module ranges. Imports, assignments, docstrings, calls,
and control-flow statements are included. Definitions, blank/comment-only gaps,
errors, and size limits separate groups. Inline comments and semicolon-separated
statements retain their complete original physical lines. Definitions nested inside
a top-level control-flow statement remain part of that module statement, without
being extracted as additional symbols.

Each group is at most **80 lines and 4,096 UTF-8 source bytes**. Statements are kept
whole; a single oversized statement is omitted rather than truncated. These limits
bound source text, not model tokens. Splitting oversized statements and handling
oversized individual lines belong to task 4.3; diagnostic reporting comes later.

Module chunks use the existing `module` kind and synthetic `<module>:N` names.
IDs include repository, file, a module namespace, and block ordinal. They are
deterministic for unchanged block structure and unaffected by blank-line relocation;
inserting/removing blocks may renumber subsequent module symbols. Existing callable
and class IDs are unchanged. Chunking version is `python-definitions-v3-modules`,
so reimporting creates a new version instead of reusing an older incomplete index.

## Module responsibilities

- `ingestion/chunker.py` owns module grouping, budgets, source slicing, and IDs.
  Source-range/slicing helpers are shared with definition chunks.
- Worker, embeddings, and storage consume the same `CodeChunk` interface and need
  no new implementation dependencies or production switches.
- Existing schemas already allow module chunks. Search/source wire fields and
  frontend types remain unchanged. Architecture/API docs explain module results.

## Verification

| Check | Result |
| --- | --- |
| Chunker tests within full suite | 13 passed |
| `python -m pytest -m 'not pretrained'` | 53 passed, 5 POSIX skips, 2 deselected |
| `ruff check .` | Passed |
| Cached/offline pretrained suite | 2 passed, 58 deselected |
| `npm test` | 5 passed |
| `npm run build` | Passed, including TypeScript checking |

Tests cover exact statement/definition boundaries, original snippets, stable IDs,
serialization, CRLF, Unicode, semicolons, line/byte grouping limits, complete source
coverage for grouped statements, oversized-statement omission, and malformed code.
Test source includes imports, calls, and a module-level raise; none is executed.

The legacy reindex/API test now covers both class and module chunks. A simulated
v2 snapshot contains no module results; reimport under v3 adds them, opens the exact
captured lines, rejects the old source version, and restores identical results
after restart. Cached Jina search/restart regressions also pass without downloads.

## Limits and continuation

Oversized statements are currently omitted. Parser error recovery can absorb
otherwise plausible following lines into an erroneous AST statement; those regions
are conservatively omitted too. Tasks 4.3 and 4.5/4.6 address splitting and omission
diagnostics. Class/method source overlap remains task 4.7. Five POSIX scanner tests
are still pending, browser acceptance is user-deferred, and the existing
Starlette/httpx deprecation warning remains.

Next: **4.3 — Bounded splitting**, including oversized module statements and the
oversized-single-line policy. Preserve module/class/callable identities and stored
snapshot consistency. See [ROADMAP.md](../../ROADMAP.md).
