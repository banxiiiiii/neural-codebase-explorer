# Hybrid dense/BM25 retrieval

Choose **Hybrid** under **Search mode**, or send `mode: "hybrid"` in the existing
search request. It combines dense and BM25 chunk rankings using equal-weight
reciprocal rank fusion (RRF), as specified in [the proposal](../neural_codebase_explorer_proposal.md).
Dense remains the default. No indexing, stored schema, or response-field change
is required to use hybrid on an existing completed snapshot.

## Candidate ranking and fusion

One request captures one active repository snapshot and encodes the query once.
Dense and lexical candidates come from the exact same captured chunks/version.
The rankers expose ungrouped candidate methods; symbol grouping occurs after fusion.
Pure dense and lexical search retain their previous full-corpus grouping behavior.

Dense candidates include every nonzero document vector, ranked by cosine, even
when scores are zero or negative. A zero query vector supplies no dense candidates.
BM25 candidates include only positive term matches. Each list sorts by descending
method score, then file path, start line, and chunk ID, before applying its window.
The bounded windows limit fusion input; current rankers still score the entire
bounded snapshot rather than using approximate/index-server search.

Policy `chunk-rrf-v1` uses:

```text
RRF(c) = sum over component rankings containing chunk c:
    1 / (k + rank(c))
```

Ranks start at 1. An absent chunk contributes zero. Duplicate chunk IDs within
one ranking count once, with ranks compacted over unique chunks. Equal IDs across
methods combine their votes only if the entire chunk data agrees. Mixed repository,
index version, or commit candidates and conflicting chunk data are rejected.
Method order is fixed as dense then BM25 for deterministic accumulation.

With default `k=60`, a chunk at dense rank 2 and BM25 rank 1 receives
`1/62 + 1/61`, approximately `0.03252`. A dense-only rank-1 chunk receives `1/61`,
approximately `0.01639`. The maximum from two methods is `2/61`. RRF uses rank
positions and does not blend raw cosine and BM25 score scales.

Final selection sorts by descending RRF score, then file path, start line, and
chunk ID. Shared grouping keeps at most one hit per symbol and exact source range,
and applies final top-K after filtering. Different fragments of a symbol never
pool votes. A fragment supported by both methods may beat a different fragment
that wins dense ranking alone. Distinct class/method ranges can still overlap.
The original winning chunk ID, source snippet, commit, and inclusive range are
returned unchanged; no snippets are stitched together.

## Configuration and scores

| Environment variable | Default | Valid values |
| --- | --- | --- |
| `NCE_DENSE_CANDIDATES` | 50 | Integer 1–2000 |
| `NCE_LEXICAL_CANDIDATES` | 50 | Integer 1–2000 |
| `NCE_RRF_K` | 60 | Integer 0–1000 |

Set these before server startup, or inject `Settings(hybrid=HybridConfig(...))`
in Python. Invalid values fail configuration/startup. The settings are not search
request fields; Section 6 requests retain mode, query, top-K, and rerank fields.
Top-K remains 1–50. Changing candidate/k policy needs a server restart but no
reindex or source-version change. Benchmark configurations must record these
settings, fusion/tokenizer policy versions, model settings, and runtime.

Windows apply before grouping, so results can contain fewer than top-K symbols
even if more symbols exist outside those windows. The backend does not expand
windows automatically. Smaller windows can reduce recall; evaluation/tuning
belongs to Phase 8. No retrieval-quality or performance advantage is claimed.

All RRF scores are relative ranking values, not probabilities. They are not
calibrated against dense cosine or BM25 scores, or between queries/configurations.
The UI provides Dense / BM25 lexical / Hybrid, mode descriptions, and server
latency. Changing mode clears results and previews before another query.

## Snapshot and failure behavior

Hybrid requires compatible saved embedding settings just like dense. Mismatch
returns 409 with a reindex message. Query encoding failure returns 503; the API
does not silently switch to lexical. Users can select lexical independently.
Empty component lists contribute nothing. An empty snapshot returns an empty
list without query encoding; if only one component supplies candidates, their
scores are still RRF contributions rather than that component's raw scores.

Fusion is stateless and stores no separate index. Restart loads vectors and
rebuilds lexical data from saved chunk text, with no live source reads, model
document encoding, or remote repository access. Failed reindexing retains the
completed hybrid corpus. An in-flight hybrid request keeps its captured snapshot
even if a replacement publishes during query encoding. Old source/diagnostic
versions then return 409, prompting a new search. Public Git results retain their
actual commit in all modes and existing commit links remain valid.

## Verification

Run the README checks and `python -m pytest tests/test_hybrid.py`. Tests verify
one-based RRF arithmetic, duplicate/rank handling, ties, chunk-level votes,
post-fusion grouping, scope/content rejection, candidate/configuration limits,
mode disagreement, source previews, independent lexical availability, failures,
restart, repository isolation, and concurrent activation during an in-flight query.
Controlled Git import and cache-only real Jina tests also exercise hybrid source
and restart consistency. Browser acceptance and production POSIX scanner checks
remain separately tracked; see [Phase 7 report](phases/phase-07-hybrid.md).
