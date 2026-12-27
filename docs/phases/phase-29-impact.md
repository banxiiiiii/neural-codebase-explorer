# Phase 29 · Change impact prediction

Codex · Stage B · Windows 11 · 2026-12-25

## Focus and implementation

Identify potential dependents of a selected symbol and help prioritize
review for a proposed interface or behavior change.

[Impact analysis](../../backend/app/exploration/impact.py) follows reverse
calls, imported calls, inheritance, dictionary references and explicit
symbol imports using breadth-first traversal. It visits a symbol once,
retains one shortest path and stops after three edges. The selected
symbol cannot reappear through a cycle.

The module fits a regularized logistic classifier once in memory from 28
authored high and low review-priority examples. Features include inverse
distance, terminal relationship, original cosine, change kind and an
interaction for signature changes. [The panel](../../frontend/src/experiments.tsx)
shows score, step count and clickable intermediate symbols. Each source
uses the version returned by the [API](../api-contract.md#stage-b-experiments-phases-2831).

## Verification

The offline demo traced a potential change in `normalize_inputs` to the
dictionary reference in `prepare_features`. Tests cover direction, indirect
callers, cycles, depth and result limits, both scenarios, unknown symbols,
invalid options, stale snapshots and source labels.

Windows 11 with Python 3.13.17. From the backend, the focused run
`python -m pytest tests/test_demo.py::test_isolated_demo tests/test_experiments.py tests/test_analysis.py -q -s`
passed all 19 tests. The combined root check
`python dev.py --env .local/phase1-backend check` passed outside the sandbox.
Backend 386 passed, 4 skipped (POSIX and opt-in network) and 5 deselected.
Both Ruff checks, 51 frontend tests, TypeScript and Vite build passed.
The existing Starlette TestClient warning remains. Browser acceptance,
human benchmark review and live explanation verification remain deferred.

## Limitations

These are synthetic review preferences. The model has no historical change
or failure labels. It does not inspect a diff or execute tests in imported
repositories. Missing static relationships and multiple paths can change
the review list. Scores cannot establish whether a change breaks a caller.
