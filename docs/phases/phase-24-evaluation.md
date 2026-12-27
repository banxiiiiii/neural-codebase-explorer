# Phase 24 · ML evaluation dashboard

Codex · Stage A · Windows 11 · 2026-12-25

## Focus and implementation

Make measurements available before importing a repository. Keep recorded
experiments, current process resources and locally trained profiles distinct.

[Report generation](../../experiments/evaluation_report.py) reads the Phase 8
provisional summary and split metrics, then evaluates the packaged classifier on
the 50 Phase 19 examples. Run `python experiments/evaluation_report.py` from
the project root with the editable backend installed to rebuild the aggregate
JSON. The benchmark run fingerprint and draft status travel with the report.
[Serving](../../backend/app/ml/evaluation.py) validates the artifact and adds
CPU time, optional psutil RSS and existing CUDA allocation counters. It
neither loads models nor reads imported files.

[EvaluationDashboard](../../frontend/src/evaluation.tsx) compares fixed
methods by split, metric and baseline, including the effect of dropping
either retriever from Hybrid. The intent matrix includes abstentions.
The history table requests up to 20 compatible local runs when an index is
selected. JSON export includes aggregate measurements and selected run fields,
excluding raw queries, source, per-question scores, session and repository IDs.

## Verification

Regenerating the report reproduced the packaged JSON. A temporary offline
wheel contained the same bytes. Tests compare the HTTP summary and test
split against the original measurements and check display, missing resource
data and export field selection. Intent accuracy was 42/50 with five abstentions.

The combined Windows 11 check `python dev.py --env .local/phase1-backend check`
passed outside the sandbox with Python 3.13.17. Backend 375 passed, 4 skipped
(POSIX and opt-in public network) and 5 deselected. Both Ruff checks, all 46
frontend tests, TypeScript and Vite build passed. The existing Starlette
TestClient warning remains. Browser acceptance, human benchmark review and
live explanation-provider checks remain deferred.

## Limitations

All judgments remain provisional. Method comparisons reuse recorded scores
without running new controlled experiments. There is no benchmark of the
selected repository or claim of a speedup. CPU time is cumulative process
time. Memory readings cover the process at refresh time.
