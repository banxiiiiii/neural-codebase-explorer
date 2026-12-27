# Phase 31 · Contrastive query embedding adaptation

Codex · Stage B · Windows 11 · 2026-12-25

## Focus and implementation

Train a temporary low-rank residual projection on top of frozen query
embeddings. Keep the base model, persisted document vectors, activated
ranker and normal Dense results intact.

- [Learning](../../backend/app/learning/service.py) selects one live impression
  per normalized question from the current repository configuration and
  version. It excludes the preview question, expired sessions and incomplete
  or zero-vector pairs. [Storage](../../backend/app/learning/store.py) assigns
  the existing stable split ordinal on the first complete pair. Every fifth
  question is reserved for validation. No new raw queries or vectors are
  persisted.
- [Adapter training](../../backend/app/ml/adapter.py) fits two matrices of
  inner dimension eight or less. It normalizes the query plus its projected
  residual. A contrastive logistic loss favors the positive document centroid
  over the negative centroid. Validation averages positive-versus-negative
  agreement per question with half credit for ties. Training requires eight
  training and two validation groups. Better agreement yields an improved
  preview. Ties and declines are inconclusive.
- [The API](../../backend/app/main.py) permits one trial at a time.
  [The panel](../../frontend/src/experiments.tsx) displays both lists and
  the simulation flag. The matrices are discarded after scoring.

## Verification

The isolated offline API used 24 training questions and six simulated
validation questions. Pair agreement went from **4/6 to 6/6**. Tests cover
repeatability, a controlled contrastive update, unchanged Dense rankings,
live session isolation, insufficient votes, failed encoding, stale versions
and preview status. No model download or live provider was required.

Windows 11 with Python 3.13.17. From the backend, the focused run
`python -m pytest tests/test_demo.py::test_isolated_demo tests/test_experiments.py tests/test_analysis.py -q -s`
passed all 19 tests. The combined root check
`python dev.py --env .local/phase1-backend check` passed outside the sandbox.
Backend 386 passed, 4 skipped (POSIX and opt-in network) and 5 deselected.
Both Ruff checks, 51 frontend tests, TypeScript and Vite build passed.
The existing Starlette TestClient warning remains. Browser acceptance,
human benchmark review and live explanation verification remain deferred.

## Limitations

The adapter learns only the final query projection. The pretrained
transformer parameters remain frozen. The method is limited to the 96 live
feedback sessions, each lasting 30 minutes. Restarting loses these vectors.
Selection bias, replayed examples and the small validation set preclude
real-world quality claims. No automatic activation or persisted adapter is
provided.
