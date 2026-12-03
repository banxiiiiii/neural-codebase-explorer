# Task 4.3 — Bounded source splitting

Date: 2026-11-28  
State: Verified complete. Stop at this checkpoint; task 4.4 is next.

## Focus and implementation

Split long functions, methods, classes, and module statements into exact source
fragments. Only task 4.3 was implemented.

Added `ingestion/splitting.py`, a pure model-independent module owning source
slicing and the shared **80-line / 4,096 UTF-8 source-byte** budgets. It walks whole
physical lines, accounts for CRLF and Unicode bytes, and emits contiguous inclusive
ranges. It neither parses nor executes source and requires no model tokenizer.

The chunker still owns parsing, logical symbols, and IDs. It now passes each
logical range through the splitter, including oversized module statements that
task 4.2 previously omitted. Ordinary module grouping remains unchanged. Split
fragments share their logical symbol ID/name, receive distinct part-indexed chunk
IDs, and use the existing `subchunk` kind. Small complete symbols keep their
original kinds and identity formulas. Chunking version is
`python-definitions-v4-split`, ensuring reimport upgrades persisted v3 snapshots.

The single-line policy is explicit: a physical line exceeding 4,096 bytes is
omitted entirely. Any preceding fragment closes before it; later source resumes
in another fragment. No snippet joins across that gap or presents a truncated
line as a complete source line. A symbol with no eligible lines produces no chunks.
The complete captured file remains available through the source endpoint.

## Module boundaries

- `splitting.py`: budgets, physical-line ranges, exact source slicing.
- `chunker.py`: AST extraction, logical grouping, symbol/chunk metadata.
- Existing worker/storage/retrieval modules accept subchunks without implementation
  changes; the Section 6 schemas already support this chunk kind.
- Search/source fields and frontend wire types remain unchanged. Architecture and
  API documentation explain fragment identity and source behavior.

## Verification

| Check | Actual result |
| --- | --- |
| Focused chunker/splitting tests | 23 passed |
| `python -m pytest -m 'not pretrained'` | 64 passed, 5 POSIX skips, 2 deselected |
| `ruff check .` | Passed |
| Cached/offline pretrained suite | 2 passed, 69 deselected |
| `npm test` | 5 passed |
| `npm run build` | Passed, including TypeScript checking |

Tests cover long decorated/async functions, classes, methods, compound module
statements, byte-driven splitting, CRLF/Unicode, exact coverage of eligible lines,
deterministic identities, distinct fragment IDs, serialization, size boundaries,
invalid budgets, and omitted oversized lines with retained neighboring source.

The API/persistence test simulates a v3 unsplit function, reimports under v4, verifies
the same symbol ID across both new fragments, opens their exact captured ranges,
and restores identical search results after restart. Existing legacy class/module
reindex tests and cached Jina search/restart regressions also pass.

## Limits and continuation

Fragments may start inside a definition and need not parse independently. Source
byte limits exclude embedding prefixes and are not a model-token guarantee.
Oversized-line omissions are not yet surfaced as diagnostics (tasks 4.5/4.6).
Class/method overlap and repeated fragment hits remain until task 4.7. Newly covered
module statements can renumber later ordinal-based module symbols, as with inserting
other module blocks. Callable/class symbol formulas remain unchanged.

Five POSIX scanner checks remain pending; browser acceptance stays user-deferred.
The pre-existing Starlette/httpx warning remains. No model weights were downloaded.

Next: **4.4 — Bounded embedding context**. Add signature/import/parent context to
embedding text while preserving these exact displayed fragments and versioning any
representation changes. See [ROADMAP.md](../../ROADMAP.md).
