# Phase 25 · Search confidence estimation

Codex · Stage A · Windows 11 · 2026-12-25

## Focus and implementation

Estimate useful votes among previously judged results on feedback-enabled
Hybrid searches. The estimate concerns original rank before adaptive sorting
and session votes. Search order and retrieval scores stay unchanged.

- [Storage](../../backend/app/learning/store.py) selects at most 200 other
  normalized question digests for the same repository configuration, index
  version and actual neural-scoring flag. It keeps the newest complete
  impression per question and requires at least one vote of each sign.
- [Calibration](../../backend/app/learning/confidence.py) uses existing training
  split ordinals. Unassigned groups wait for the ranker split. It fits a
  regularized logistic curve to reciprocal original rank with equal question
  weights and validates on every fifth assigned group. At least 24 training
  and 6 validation groups are required. The model is fit in memory for each
  eligible search. Estimates are withheld unless validation Brier error beats
  the training mean vote-rate predictor by more than 0.000001.
- [Search insights](../../frontend/src/insights.tsx) show eligibility,
  validation results, simulation context and conditional estimates. Missing
  data, an inconclusive fit or unavailable storage cannot yield percentages.

## Verification

Tests exercise sample isolation, repeated questions, exclusion of the current
query, reverse preferences, validation failure and readiness. The isolated
demo test verifies the simulation marker and 30 eligible questions after replay.

The combined Windows 11 check `python dev.py --env .local/phase1-backend check`
passed outside the sandbox with Python 3.13.17. Backend 375 passed, 4 skipped
(POSIX and opt-in public network) and 5 deselected. Both Ruff checks, all 46
frontend tests, TypeScript and Vite build passed. The existing Starlette
TestClient warning remains. Browser acceptance, human benchmark review and
live explanation-provider checks remain deferred.

## Limitations

Feedback is sparse and actively selected. This is a pilot estimate for judged
results. Its probability of relevance has no independent validation. It can
only distinguish original ranks. Reindexing changes the sample scope.
No real-user calibration or deployment threshold is established.
