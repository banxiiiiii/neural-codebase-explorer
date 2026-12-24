# Phase 15 — Ranking comparison

Owner: Codex · Windows 11

## Focus

Compare methods on one version with one query encoding.

## Implementation and module responsibilities

`retrieval/comparison.py` shares two scored lists, applies configured RRF before grouping and reports wall and stage timings. `compare.tsx` aligns symbols and retains source ownership per cell. Models shows the configured revisions and actual runtime devices.

## Verification

`python dev.py --env .local/phase1-backend check` — 324 backend passed, 4 skipped, 2 deselected. Ruff passed. 31 frontend passed and production build passed. API parity for all four columns with an injected reranker, one encode, partial failure, stale version and frontend fragment alignment passed.

## Limitations

Stage durations share work and cannot estimate standalone latency.
