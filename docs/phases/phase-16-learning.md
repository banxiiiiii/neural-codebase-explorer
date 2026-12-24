# Phase 16 — Adaptive ranking

Owner: Codex · Windows 11

## Focus

Separate immediate feedback from persistent model training and manual activation.

## Implementation and module responsibilities

`learning/feedback.py` keeps expiring server-owned impressions. It blends Rocchio similarity with original ranks and honors direct votes. `store.py` retains numeric features, labels, a local query digest and distinct validation groups in learning.sqlite3. `trainer.py` fits an L2-regularized linear ranker on weighted preference differences. The service coalesces background jobs. The Models view compares eligible runs, activates only by explicit action and supports rollback.

## Verification

`python dev.py --env .local/phase1-backend check` — 326 backend passed, 4 skipped, 2 deselected. Ruff passed. 32 frontend passed and production build passed. An injected-encoder test submits 30 simulated queries, checks idempotent votes, undo, group disjointness, activation conflicts, persistence across restart and rollback. Frontend verifies the vote payload.

## Limitations

Pilot thresholds are configurable in trainer.py. Metrics over voted examples are selection biased and provisional.
