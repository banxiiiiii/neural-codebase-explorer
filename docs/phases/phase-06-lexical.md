# Phase 6 — BM25 lexical retrieval

Date: 2026-11-29  
Owner: Codex  
State: Verified complete for portable lexical retrieval and snapshot persistence.
Supported-platform scanner and deferred user browser acceptance remain separate
application acceptance gates. Phase 7 has not started.

## Focus and implementation

Add real BM25 over the same indexed corpus as dense retrieval, preserve Section 6
results and exact source ranges, and rebuild lexical state deterministically after
restart. A minimal Dense / BM25 selector also makes this increment usable through
the existing frontend; hybrid controls and fusion remain Phase 7 work.

`retrieval/tokenization.py` defines policy `python-bm25-v1`: Unicode NFKC/case-folding,
whole identifiers plus unique snake/camel/acronym/digit parts per occurrence,
punctuation/path boundaries, and no stemming or stopwords. The identical tokenizer
handles code and natural-language queries. Whole terms and parts allow exact symbol
names and descriptive queries to share vocabulary without introducing synonyms.

`retrieval/lexical.py` implements BM25 using standard-library math and immutable
length/posting data. It scores stored `embedding_text`, preserving the same chunks
and bounded structural context used for dense embedding. Parameters are fixed at
`k1=1.5`, `b=0.75` with positive log IDF. Query terms contribute once in stable sorted
order. Corpus statistics count all chunks/fragments before grouping; only positive
matches are returned. Empty, punctuation-only, and no-match cases return no filler
results. Hand-calculated numeric tests verify frequency, IDF, and length terms.

Shared `grouping.py` selects the best symbol/range hits after scoring. New
`retrieval/results.py` maps original winning chunks to unchanged response fields
for both modes. Dense still clamps cosine values; lexical scores can exceed 1.
Neither module reconstructs snippets or combines noncontiguous source.

Every `Snapshot` now builds its lexical index in `__post_init__` from the exact
chunks owned by its dense index. This includes new candidates and restored legacy
snapshots. SQLite chunk text is sufficient for restart; no extra disk index,
migration, worktree scan, embedding, or chunking-version bump is needed. Building
lexical state before activation keeps it attached to the same completed snapshot
as source, reports, and vectors. Current lexical policy applies to saved chunks
on restart; future evaluations must record the policy version and runtime.

The API accepts `mode: "lexical"` through the existing schema and skips query
encoding/locking and encoder-configuration checks for that branch. Dense behavior
and default mode remain intact. A changed encoder therefore requires reindexing
for dense search while allowing lexical search over saved chunks. Hybrid/rerank
remain rejected. Existing validation, repository isolation, and source guards apply.

Frontend `search-controls.tsx` owns mode/query controls. `main.tsx` sends the selected
mode, clears results/previews on a mode change, and shows mode plus request latency.
`api.ts` names available modes without changing wire fields. API/architecture/storage
docs, README, [lexical policy](../lexical-search.md), and the roadmap were updated.

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `tokenization.py` | Independently testable, versioned document/query terms |
| `lexical.py` | Per-snapshot postings, corpus statistics, BM25 scoring |
| `grouping.py`, `results.py` | Shared deterministic selection and unchanged result mapping |
| `storage/models.py` | Construct lexical state with new/restored snapshots |
| `main.py` | Mode dispatch, validation, dense-only encoder guard |
| `search-controls.tsx`, `main.tsx`, `api.ts` | Available controls, selected request mode, results/latency, wire types |

Storage/scanner/worker responsibilities remain intact. No imported code is executed,
no extra package or pretrained download is required, and no retrieval-quality claim
is made without the later benchmark.

## Verification

Environment: native Windows, Python 3.13.17 in `.local/phase1-backend`, existing
frontend dependencies and npm shim. Backend TestClient uses loopback socket access
outside the restricted sandbox. Browser checks remain deferred.

| Check | Actual outcome |
| --- | --- |
| `python -m pytest -m 'not pretrained' -q -o faulthandler_timeout=20` | 200 passed, 11 skipped, 2 deselected |
| `python -m ruff check .` | Passed |
| Cached/offline pretrained suite | 2 passed, no model downloads |
| `npm test` | 16 passed |
| `npm run build` | Passed, including TypeScript checking |

The 18 new lexical cases cover tokenization (including Unicode/path/identifier
forms), a hand-computed full BM25 score above 1, repeated/query-order terms,
frequency saturation, length normalization, zero/common/unmatched terms, deterministic
ties/rebuilds, repository/version rejection, grouping and exact-range deduplication,
HTTP source equivalence, changed/unavailable query encoders, no-scan/no-embedding
restart, failed and successful reindexing, empty/isolated repositories, pending
snapshot reads, and a real long function whose winning tail fragment opens exact
inclusive source lines. Stored fragments remain available after restart.

The existing controlled Git-import test now also verifies lexical commit/version
metadata and identical restored results. Dense fixture/persistence tests and the
two cached real Jina retrieval/restart cases remain passing. Cache settings used
`HF_HUB_OFFLINE=1`, `NCE_TEST_PRETRAINED=1`, and `OMP_NUM_THREADS=4`, as in prior phases.
No live public download was needed or rerun for this retrieval-only increment.

Frontend tests add lexical request/score/range handling, selected mode rendering,
and busy/empty control states. Checks use client mocks and server rendering, so
they do not certify browser interaction or effect timing.

## Limits and continuation

The ordinary suite skips nine POSIX-dependent checks and two opt-in network cases.
Those platform gates remain pending on this Windows host; historical live GitHub
results belong to Phase 5. The pre-existing Starlette/httpx warning remains.

Lexical matching is OR-style token matching rather than an exact-only identifier
filter or phrase language; identifier parts and structural context can produce
additional matches. All fragments affect BM25 corpus statistics before grouping.
Shared class/method overlap policy remains intentional. There is no stemming,
field boosting, benchmark tuning, synonym expansion, or quality/performance claim.
Indexing still produces dense vectors and startup validates Qdrant; lexical-only
ingestion/recovery is outside this phase.

No Phase 6 implementation checklist items remain. Next feature increment:
**Phase 7 — hybrid dense/BM25 retrieval with reciprocal rank fusion**, using the
same stored corpus, snapshot references, result schema, and grouping rules.
