# Phase 13 — Whole repository map

Owner: Codex · Windows 11

## Focus

Locate search hits among indexed Python symbols.

## Implementation and module responsibilities

`exploration/symbols.py` aggregates split symbols. `exploration/map.py` computes and caches UMAP coordinates and HDBSCAN groups in a bounded background worker. The D3 Canvas and keyboard list open version-owned previews through SearchSession. Queries change highlighting only.

## Verification

`python dev.py --env .local/phase1-backend check` — 321 backend passed, 4 skipped, 2 deselected. Ruff passed. 30 frontend passed and production build passed. A separate seeded smoke test projected 60 synthetic 32-dimensional vectors twice with identical outputs. The first call took 32.38 s including cold imports and compilation. Tests cover stale scope, grouped fragments, zero vectors and linked previews.

## Limitations

Small, repeated or unavailable projections use a labeled circular layout. User visual acceptance remains pending.
