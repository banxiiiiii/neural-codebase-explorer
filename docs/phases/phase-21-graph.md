# Phase 21 · Graph-based code understanding

Codex · Windows 11 · 2026-12-25

## Focus and implementation

Navigate inferred Python relationships in one completed snapshot. Keep the
embedding map separate so users can distinguish similarity from references.

- [structure.py](../../backend/app/exploration/structure.py) parses saved files
  with Tree-sitter and aligns named definitions with indexed start lines.
  It extracts imports, aliases, calls, dictionary references, inheritance and
  class membership without executing code. It limits body analysis to about
  8,192 syntax tokens. Incomplete functions are excluded from later pair and
  outlier analyses.
- [graph.py](../../backend/app/exploration/graph.py) resolves unique qualified
  names and records reverse links. Direct neighbors appear first. Each direct
  neighbor distributes a unit of weight among its neighbors. Indirect proximity
  is the resulting weight divided by one plus that weight. Ranking combines
  75% proximity and 25% nonnegative embedding cosine. One intermediate symbol
  is shown for each two-step path.
- [routes.py](../../backend/app/exploration/routes.py) checks repository and
  version before lazily building the analysis. A lock guards a one-snapshot
  cache keyed by object identity. [Graph](../../frontend/src/analysis.tsx)
  shows direction, intermediate names and exact first-fragment source links.
  Selecting a link moves the focus to that symbol.

## Verification

[test_analysis.py](../../backend/tests/test_analysis.py) covers imported
aliases, dictionary references, self calls, containment, inheritance, duplicate
definitions, two steps, source ranges and stale versions. UI tests cover paths
and labels. A local demo check connected `normalize_inputs` to its dispatcher
`prepare_features` via a dictionary reference.

The combined Windows 11 run of `python dev.py --env .local/phase1-backend check`
passed outside the sandbox after a fixture path failure inside it. Backend
365 passed, 4 skipped (POSIX and opt-in network), 5 deselected. Both Ruff
checks, 42 frontend tests, TypeScript and Vite build passed. Starlette emitted
its existing TestClient warning. Manual browser acceptance, live explanation
checks and human evaluation remain deferred.

## Limitations

Static links can miss dynamic dispatch, external libraries, wildcard imports,
shadowing and package roots. Ambiguous targets are skipped. Graph ranking uses
fixed propagation and saved embeddings. A trained GNN and change-impact
prediction remain future experiments. No graph relevance study has been run.
