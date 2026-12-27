# Phase 30 · Intelligent query expansion

Codex · Stage B · Windows 11 · 2026-12-25

## Focus and implementation

Offer an interpretable pseudo-relevance feedback experiment. Preserve the
original submitted query and show BM25 with and without expanded terms.

[Expansion](../../backend/app/retrieval/expansion.py) examines the first five
BM25 and up to five positive Dense hits from one snapshot. It tokenizes
symbol names, removes original terms and common identifiers, and keeps
identifiers of length 3–64. Each eligible term receives inverse-rank credit
scaled by log inverse document frequency. Sorting uses a deterministic
lexical tie break. When the encoder is unavailable or incompatible, lexical
feedback remains available.

The default is three terms, adjustable from one to five. Original BM25
terms keep their weight. Only the displayed new terms receive 0.4 of their
BM25 contribution. Existing grouping selects the winning fragments.
[Experiments](../../frontend/src/experiments.tsx) lets the user inspect both
rankings side by side with versioned source links.

## Verification

For the demo forecasting question the offline API returned
`normalize_inputs`, `features` and `prepare`. Tests check parity with
ordinary BM25, exclusion of existing terms, limits, fallback after encoding
failure, stale requests, no implicit votes and separate UI columns.

Windows 11 with Python 3.13.17. From the backend, the focused run
`python -m pytest tests/test_demo.py::test_isolated_demo tests/test_experiments.py tests/test_analysis.py -q -s`
passed all 19 tests. The combined root check
`python dev.py --env .local/phase1-backend check` passed outside the sandbox.
Backend 386 passed, 4 skipped (POSIX and opt-in network) and 5 deselected.
Both Ruff checks, 51 frontend tests, TypeScript and Vite build passed.
The existing Starlette TestClient warning remains. Browser acceptance,
human benchmark review and live explanation verification remain deferred.

## Limitations

Frequent, misleading or unrelated initial hits can cause topic drift.
The weight and term cap are pilot settings. There is no verified retrieval
gain. Fixed modes and the frozen Phase 8 benchmark retain the original query.
