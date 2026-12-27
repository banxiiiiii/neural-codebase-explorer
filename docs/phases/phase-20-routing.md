# Phase 20 · Intelligent search routing

Codex · Windows 11 · 2026-12-25

## Focus and implementation

Offer an explicit Auto mode while preserving Dense as the default. Select a
retriever before query encoding, so lexical routes can avoid embedding work.

[router.py](../../backend/app/ml/router.py) uses a three-nearest-neighbor
classifier over 20 authored routing preferences. It restricts examples to
the Phase 19 intent, then uses squared distance on term coverage and word
count capped at ten and divided by ten. Each neighbor votes once. With no
matching terms, Auto tries Dense. With matches but no clear intent, it uses
Hybrid. Incompatible encoders and failed query encoding fall back to BM25.

[main.py](../../backend/app/main.py) passes the selected mode and the same
snapshot through existing retrieval. The [API](../api-contract.md#automatic-routing-phase-20)
reports the resolved mode and reason. Search controls expose Auto separately.
The explanation panel uses the resolved method. Feedback and reranking remain
available with explicit Hybrid.

## Verification

[test_router.py](../../backend/tests/test_router.py) checks all three routes
against manual results, incompatible encoders, failed encoding, uncertain
intent and invalid options. The React test covers explicit selection and help.
On the offline demo, `normalize_inputs` chose BM25, the initial forecasting
question chose Dense and “What tests cover normalization?” chose Hybrid.

The combined Windows 11 run of `python dev.py --env .local/phase1-backend check`
passed outside the sandbox after a fixture path failure inside it. Backend
365 passed, 4 skipped (POSIX and opt-in network), 5 deselected. Both Ruff
checks, 42 frontend tests, TypeScript and Vite build passed. Starlette emitted
its existing TestClient warning. Manual browser acceptance, live explanation
checks and human evaluation remain deferred.

## Limitations

The preferences are a pilot policy. No benchmark labels or user votes were
used. A route can be wrong. Compare against fixed modes on independent
judged queries before claiming quality or latency improvements.
