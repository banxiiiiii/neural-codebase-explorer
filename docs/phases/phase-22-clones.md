# Phase 22 · Semantic clone candidates

Codex · Windows 11 · 2026-12-25

## Focus and implementation

Compare a selected complete function or method to other indexed callables.
Show the evidence and let the user open both sources while retaining the seed.

- [Training](../../experiments/clones/train.py) creates 96 labeled pairs
  from 16 original example groups, using the offline encoder for reproducibility.
  It fits class-balanced logistic regression and exports numeric coefficients
  in [clone_weights.py](../../backend/app/exploration/clone_weights.py).
  With the editable backend and analytics extra installed, run
  `python experiments/clones/train.py` from the project root to regenerate them.
- [clones.py](../../backend/app/exploration/clones.py) compares normalized syntax
  triples, operation overlap and equality, parameter count agreement, branch
  count agreement and cosine of saved symbol vectors. A simple zero-initialized
  addition loop can match a sum call. It skips incomplete or trivial bodies,
  excludes the seed and retains scores of at least 0.65.
- [Clones](../../frontend/src/analysis.tsx) shows syntax, operations and cosine
  beside each candidate and links the two source previews to the same snapshot.

## Verification

The training command ran with the existing local environment. The script
passed Ruff. [Tests](../../backend/tests/test_analysis.py) cover renamed code,
a changed operator, a loop versus a built-in mean calculation, differing
format specifiers, excluded classes and version checks. The mean example
resembles training examples and is a regression check. The offline demo
returned `coverage` for `mean_estimate`. The UI test checks original-source
access and component scores.

The combined Windows 11 run of `python dev.py --env .local/phase1-backend check`
passed outside the sandbox after a fixture path failure inside it. Backend
365 passed, 4 skipped (POSIX and opt-in network), 5 deselected. Both Ruff
checks, 42 frontend tests, TypeScript and Vite build passed. Starlette emitted
its existing TestClient warning. Manual browser acceptance, live explanation
checks and human evaluation remain deferred.

## Limitations

The tiny synthetic training set cannot establish real-world precision or
recall. Scores are uncalibrated and can change with the encoder. Shared
operations can mask different argument order or behavior. The loop
normalization is approximate. Review each pair before refactoring. No
function was run or changed by the detector.
