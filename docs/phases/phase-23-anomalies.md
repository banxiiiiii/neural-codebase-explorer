# Phase 23 · Code anomaly detection

Codex · Windows 11 · 2026-12-25

## Focus and implementation

Surface unusual complete functions and methods across the selected snapshot.
Present measurable differences for review without assigning defect labels.

[structure.py](../../backend/app/exploration/structure.py) counts source lines,
parameters, branching constructs, branch nesting and calls. The local
[Isolation Forest](../../backend/app/exploration/anomalies.py) builds 64
random partition trees with seed 23, sampling up to 128 functions per tree.
It uses average corrected path length for scoring. Fewer than eight complete
callables or identical feature rows yield no results.

The [API](../api-contract.md#snapshot-analysis-phases-2123) returns scores
at least 0.55 with up to two nonzero deviations from the repository median,
ordered by absolute deviation divided by population standard deviation.
[Anomalies](../../frontend/src/analysis.tsx) shows counts, values and medians
with versioned source links. It works independently of the selected hit.

## Verification

[Tests](../../backend/tests/test_analysis.py) verify repeated scores, identical
inputs, subsampling, the highest-ranked unusual fixture, result bounds, small
repositories and stale requests. UI tests cover small sets and median display.
The offline sample had 35 complete callables. The highest reported score was
about 0.668 for `fill_gaps`.

The combined Windows 11 run of `python dev.py --env .local/phase1-backend check`
passed outside the sandbox after a fixture path failure inside it. Backend
365 passed, 4 skipped (POSIX and opt-in network), 5 deselected. Both Ruff
checks, 42 frontend tests, TypeScript and Vite build passed. Starlette emitted
its existing TestClient warning. Manual browser acceptance, live explanation
checks and human evaluation remain deferred.

## Limitations

The threshold is exploratory. A short, valid helper can appear unusual.
The displayed differences describe the source, without attributing the score
to specific tree splits. Assess usefulness on real repositories before
changing the threshold. Small repositories cannot support this analysis.
