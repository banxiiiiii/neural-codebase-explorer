# Phase 7 — Hybrid retrieval and mode selection

Date: 2026-11-29  
Owner: Codex  
State: Verified complete for portable hybrid retrieval and snapshot lifecycle.
Production POSIX scanner and deferred user browser acceptance remain separate
application gates. Phase 8 has not started.

## Focus and resulting behavior

Combine dense and BM25 rankings from one completed snapshot with reciprocal rank
fusion (RRF), preserve exact source references, and expose Dense / BM25 lexical /
Hybrid through the UI. No Section 6 request/response fields, stored schemas, or
chunking versions changed. Dense remains the default and reranking remains unavailable.

Dense and BM25 now expose ungrouped candidate methods, using their existing scoring
and deterministic score/path/start/ID ordering. Their pure-mode `search` methods
continue grouping over the complete scored corpus. This avoids losing fragments
before hybrid fusion while preserving Phase 6 standalone ranking behavior.

The pure `reciprocal_rank_fusion` implementation assigns one-based unique ranks
and adds `1/(k+rank)` per participating method for each exact chunk ID. It ignores
raw score scales, counts duplicate IDs once per method, and rejects mixed repository/
version/commit data or conflicting contents for the same ID. Different fragments
of a symbol never pool votes. After fusion, shared grouping selects one hit per
symbol/exact range and applies final top-K. The winning original code, ID, commit,
and inclusive source range are returned without concatenating snippets.

Composition validates that both rankers hold the same captured chunks. Default
policy `chunk-rrf-v1` uses 50 candidates per method and k=60. Validated settings
`NCE_DENSE_CANDIDATES` / `NCE_LEXICAL_CANDIDATES` accept 1–2000 and `NCE_RRF_K`
accepts 0–1000. Windows apply before grouping and may underfill final top-K; they
are not automatically expanded. Rankers still score the bounded full corpus.

The API takes one snapshot reference and encodes once for hybrid, then uses its
matching vector/lexical indexes throughout. Compatible embeddings are required;
mismatch returns 409, and encoding failure returns 503 without silently falling
back to lexical. Lexical remains independently available. Empty snapshots return
no results without encoding. An empty component list contributes no votes.

Fusion stores no additional disk state. Restart restores vectors and deterministically
rebuilds lexical data from saved chunks. Policy changes require server restart,
not reindexing or source-version changes. Benchmark runs must record the fusion
version, windows, k, lexical policy, model settings, and runtime.

Frontend controls add Hybrid with a mode description explaining combined rankings
and relative scores. Existing mode/latency display, mode-change clearing, source
preview guards, and commit links apply to all modes. RRF values are not probabilities
or calibrated cosine/BM25 values. At default k, two methods contribute at most 2/61.
API/types, README, architecture/storage/lexical docs, `.env.example`, and
[hybrid operations](../hybrid-search.md) were updated together.

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `retrieval/dense.py`, `lexical.py` | Reusable chunk scoring, bounded ungrouped candidates, unchanged standalone grouped search |
| `retrieval/grouping.py` | Shared deterministic ordering and final symbol/exact-range grouping |
| `retrieval/fusion.py` | Pure RRF arithmetic, duplicate/rank handling, scope/content validation, result selection |
| `retrieval/hybrid.py` | Immutable validated configuration and composition of two rankers over one corpus |
| `config.py` | Startup/environment policy configuration |
| `main.py` | Single-snapshot dispatch, encoding/configuration/failure behavior |
| `frontend/src/search-controls.tsx`, `api.ts` | Three mode controls, labels/descriptions, matching types |

Encoding, ingestion, storage ownership, and source rendering remain independent
of fusion. Tests inject original encoders/transports and never execute imported code.

## Verification

Environment: native Windows, Python 3.13.17 in `.local/phase1-backend`, existing
frontend dependencies and npm shim. TestClient backend checks use the required
loopback socket access outside the restricted sandbox. No browser checks ran.

| Check | Actual outcome |
| --- | --- |
| `python -m pytest tests/test_hybrid.py -q` | 28 passed |
| `python -m pytest -m 'not pretrained' -q -o faulthandler_timeout=20` | 228 passed, 11 skipped, 2 deselected |
| `python -m ruff check .` | Passed |
| Cached/offline pretrained suite | 2 passed, including hybrid/source/restart; no model downloads |
| `npm test` | 18 passed |
| `npm run build` | Passed, including TypeScript checking |

Focused cases verify hand-computed RRF values, rank-1/default/zero-k behavior,
per-ranker duplicate suppression with compact ranks, empty/single rank lists,
unmerged symbol fragments, exact-range deduplication, class/method overlap, final
ties, repository/version/commit/content rejection, ungrouped candidate windows,
same-corpus enforcement, zero vectors/no lexical matches, configuration bounds
and environment parsing, source-equivalent HTTP results, and all mode contracts.

An original two-dimensional fixture makes dense and lexical winners disagree;
hybrid returns the expected chunk with the exact sum of reciprocal ranks. Tests
also exercise changed/query-failing encoders, independently usable lexical mode,
failed/successful reindex, stale source guards, no-scan/no-document-encoding restart,
and repository isolation before ranking.

The concurrency test blocks a hybrid query inside encoding, publishes an empty
replacement without acquiring the held encoding lock, then verifies the in-flight
response still contains the previous version's correct dense/BM25 fused results.
Subsequent queries observe the new empty snapshot. This tests a real activation
boundary rather than merely asserting both rankers were called.

The existing controlled public Git test now checks hybrid commit/version and
identical restored results. The real cached Jina API test checks hybrid relevance
to the original sample, exact source slices, bounded RRF scores, and identical
results after restart without document re-encoding. Model checks use the prior
`HF_HOME` / `SENTENCE_TRANSFORMERS_HOME` caches with `HF_HUB_OFFLINE=1`,
`NCE_TEST_PRETRAINED=1`, and `OMP_NUM_THREADS=4`. No live repository downloads
were needed or rerun for this retrieval-only phase.

Frontend tests verify all mode options, selected Hybrid labeling and score
description, hybrid request fields, and preserved RRF score/version/range. Existing
source/diagnostic/import cases remain passing. Checks use mocks/server rendering,
so browser interaction and effect timing are not certified.

## Limits and continuation

The ordinary suite skips nine POSIX-dependent checks and two opt-in live-network
cases. Supported-platform scanner verification remains pending on this Windows
host. Browser acceptance remains deferred to the user after goal features finish.
The pre-existing Starlette/httpx deprecation warning remains.

RRF is an equal-weight rank policy, not a relevance guarantee. Candidate windows
can exclude useful symbols and underfill top-K after grouping. Zero/negative dense
similarities can still receive rank votes; there is no semantic-confidence cutoff.
Different fragments may compete without pooling their evidence. The original
class/method overlap rule remains intentional. No reranking or quality/performance
improvement is claimed without the planned benchmark.

No Phase 7 implementation checklist items remain. Next feature increment:
**Phase 8 — reproducible retrieval benchmark** comparing BM25, pretrained dense,
and hybrid on the same pinned corpus and reviewed relevance judgments.
