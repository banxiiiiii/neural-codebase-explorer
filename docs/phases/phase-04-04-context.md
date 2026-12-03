# Task 4.4 — Bounded embedding context

Date: 2026-11-28  
State: Verified complete. Stop here; task 4.5 is next.

## Focus and implementation

Give source fragments their signature, import, and parent context without changing
displayed code. Only task 4.4 was implemented.

Added `ingestion/context.py`, a pure formatter with a **1,024 UTF-8 byte** prefix
budget. Fields have individual caps: file 192 bytes, qualified parent name 128,
symbol 192, language 16, signature 256, parent header 192, and imports 256. The
overall budget takes precedence; later fields may be shortened or omitted.
Whitespace is normalized and clipping preserves UTF-8 boundaries with an ellipsis.
These limits apply to embedding metadata, not the actual stored file/symbol names.

The chunker extracts definition headers before their bodies and passes the immediate
class header when walking nested definitions. Decorated and async definitions retain
their original display source. Signatures are capped early at 256 bytes. It collects
the first four distinct valid module-level import statements, each capped early,
including future/relative imports and aliases. Conditional and class/function-local
imports are not represented as module imports. No module import, annotation, default
expression, or decorator is executed or resolved.

Every fragment of a logical symbol receives the same prefix, including fragments
whose source no longer contains their signature. Module blocks receive import
context without an invented definition signature. Existing file/class/symbol/language
labels remain. Prefix construction is independent from AST parsing and source
splitting, so future representation work can replace the formatter separately.

Chunking version is `python-definitions-v5-context`. Reimporting unchanged source
rebuilds vectors under a new index version. Source text, source ranges, content
hashes, and symbol ID formulas are unchanged. Stored chunks persist the enriched
embedding text through the existing SQLite/Qdrant pipeline; no wire fields,
frontend types, or storage schema changes were required.

## Verification

| Check | Actual result |
| --- | --- |
| Context tests | 6 passed |
| `python -m pytest -m 'not pretrained'` | 71 passed, 5 POSIX skips, 2 deselected |
| `ruff check .` | Passed |
| Cached/offline pretrained suite | 2 passed, 76 deselected |
| `npm test` | 5 passed |
| `npm run build` | Passed, including TypeScript checking |

Tests cover multiline async signatures, immediate nested-class parent headers,
signature reuse across fragments, bounded/unique imports, exclusion of conditional
and local imports, Unicode clipping, metadata normalization, module contexts, and
unchanged source/content/symbol identities when import context changes.

An API/storage test simulates v4 context, reimports the same source under v5,
checks the new version and unchanged symbol IDs/source preview, verifies enriched
signatures/imports in stored chunks, and restores identical results after restart.
Cached Jina retrieval/restart regressions also pass. No weights were downloaded.

## Limits and continuation

The 1,024-byte prefix plus 4,096 source bytes and two separator bytes bounds stored
embedding text to **5,122 bytes**, excluding the encoder task prompt. This is not a
model-token guarantee; the Jina adapter still enforces its 2,048-token cap. Field
priority may omit imports for exceptionally long paths/names/signatures. Import
selection is syntactic, not dependency resolution or usage analysis. Retrieval
quality improvements are not claimed before Phase 8 evaluation.

Oversized-line/parser omissions still need diagnostics, and grouping remains task
4.7. Five POSIX scanner checks remain pending, browser acceptance stays deferred,
and the existing Starlette/httpx warning remains.

Next: **4.5 — Parser diagnostics**. Report recoverable syntax errors and omitted
definitions while retaining valid chunks. Preserve the new context bounds and exact
source behavior. See [ROADMAP.md](../../ROADMAP.md).
