# Phase 14 — Similar code

Owner: Codex · Windows 11

## Focus

Navigate from any match or point to related implementations.

## Implementation and module responsibilities

`exploration/neighbors.py` uses the original normalized symbol vectors, excludes the seed, drops duplicate ranges and opens the closest eligible fragment. Explorer keeps the query visible while the Similar tab changes selection.

## Verification

`python dev.py --env .local/phase1-backend check` — 323 backend passed, 4 skipped, 2 deselected. Ruff passed. 30 frontend passed and production build passed. Tests cover stale versions, foreign IDs, split neighbors, exclusion and closest-line selection. No encoding is required.

## Limitations

Document proximity is a navigation hint. Relevance is unreviewed.
