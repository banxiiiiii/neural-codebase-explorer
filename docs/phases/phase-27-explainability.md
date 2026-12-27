# Phase 27 · Ranking explanations

Codex · Stage A · Windows 11 · 2026-12-25

## Focus and implementation

Expose the score and evidence that produced each initial result while
keeping model-generated answers optional and separate.

- [BM25](../../backend/app/retrieval/lexical.py) shares its term scoring
  calculation with [score decomposition](../../backend/app/retrieval/rationale.py).
  Matched indexed terms can include file names and symbol context.
  Long explanations aggregate the smallest terms.
- [Hybrid retrieval](../../backend/app/retrieval/hybrid.py) makes the actual
  raw candidate lists available for the request. Each winning fragment gets
  a contribution of 1 / (configured constant + raw rank) per included list.
  Feedback searches use their existing comparison candidates.
- An activated ranker uses the exact feature vector and weights retained for
  that request. Signed products sum to the linear ranking score. Neural and
  dense scores are shown without fabricated attributions. The API keys
  explanations by chunk ID and preserves all original result fields.
- [RankDetails](../../frontend/src/insights.tsx) distinguishes prior, initial
  and feedback-adjusted positions. No extra model call or code execution occurs.

## Verification

Tests cover Dense, lexical, Hybrid, Auto, injected neural scoring and
activated ranking. Contribution sums match the scoring stage and learned
totals follow the actual sorted order. UI tests check escaping, negative
and positive values, rank movement and simulated estimate labels.

The combined Windows 11 check `python dev.py --env .local/phase1-backend check`
passed outside the sandbox with Python 3.13.17. Backend 375 passed, 4 skipped
(POSIX and opt-in public network) and 5 deselected. Both Ruff checks, all 46
frontend tests, TypeScript and Vite build passed. The existing Starlette
TestClient warning remains. Browser acceptance, human benchmark review and
live explanation-provider checks remain deferred.

## Limitations

Contributions describe score arithmetic. Causal effects remain unknown.
The UI does not attribute embedding dimensions or neural tokens. Later
votes can reorder hits. Their new positions are shown separately. Lexical
explanations require another pass over the matched postings.
