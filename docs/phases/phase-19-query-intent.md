# Phase 19 · Query intent classification

Codex · Windows 11 · 2026-12-25

## Focus

Show the likely purpose of a submitted English query. Preserve selected search
mode, hit order, snapshot, one-based inclusive source ranges and feedback.
Allow search to proceed without the classifier. Automatic routing is separate.

## Implementation and responsibilities

- [Training](../../experiments/intent/train.py) fits a binary-term TF-IDF
  vectorizer (minimum two training documents per feature, L2 normalization)
  and multinomial logistic regression (C = 12). Only the 100 original
  [training queries](../../experiments/intent/train.json) enter the fit.
  It exports labels, intercepts, IDFs and coefficients as versioned JSON.
- [Runtime](../../backend/app/ml/intent.py) shares feature extraction with
  training. It recognizes identifier shapes, single tokens, calls and words.
  It validates the packaged JSON once, computes the softmax scores locally
  and caches only the model. No scikit-learn import or pretrained weights are
  needed for serving. Missing or invalid JSON disables predictions until restart.
- The classifier abstains when only filler terms match, no features match,
  the top score is below 0.45 or its lead is below 0.12. These are heuristic
  thresholds. For example, “normalization of inputs” matched only “of” and
  now yields **Uncertain**.
- [Search](../../backend/app/main.py) attaches the [optional prediction](../api-contract.md#query-intent-phase-19)
  after retrieval. The [React summary](../../frontend/src/search-controls.tsx)
  uses the existing search response lifecycle and shows the score on expansion.
  There is no additional HTTP call or user-query training log.

## Reproduction and provisional evaluation

From the project root with the editable backend environment active, install
the optional analytics dependencies if needed. Training here used scikit-learn 1.6.1.

```sh
python -m pip install -e "./backend[analytics]"
python experiments/intent/train.py
```

The command fits in memory, checks the JSON scorer against scikit-learn
to absolute tolerance 1e-10 for examples with recognized features, checks
abstention for empty vectors and prints mistakes and metrics. Add `--export`
to replace the packaged model and restart the backend to pick up the change.

The [evaluation set](../../experiments/intent/holdout.json) has ten original
queries per class. No duplicate query text occurred across the two intent
splits or between them and the 60 Phase 8 queries after case and whitespace
normalization. No retrieval judgments were used or changed.

Rows give expected intent and columns give predictions.

| Expected | Exact | Semantic | Tests | Classes | Similar | Uncertain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Exact symbol | 10 | 0 | 0 | 0 | 0 | 0 |
| Semantic | 0 | 9 | 0 | 0 | 0 | 1 |
| Test discovery | 0 | 0 | 8 | 0 | 0 | 2 |
| Class discovery | 0 | 0 | 1 | 8 | 0 | 1 |
| Similarity | 0 | 1 | 1 | 0 | 7 | 1 |

Accuracy was **84%** (42/50, abstentions counted as misses), coverage **90%**
(45/50) and macro F1 **0.8825** over the five target classes. Abstentions
count as false negatives for the expected class. Three queries received a
wrong label and five received no decision.

## Verification

- `python dev.py --env .local/phase1-backend check` passed on Windows 11
  with Python 3.13.17 outside the sandbox after a sandbox fixture access
  failure. Backend 353 passed, 4 skipped (POSIX and optional network) and
  5 deselected. Both Ruff checks passed. All 37 frontend tests, TypeScript
  and Vite build passed. The existing Starlette TestClient warning remains.
- Eleven dedicated backend cases cover all five example intents, abstention,
  bad model data, missing model, no hits, feedback and result parity with the
  classifier disabled in all three modes. Two UI tests cover the score and
  uncertainty display. The training script also passed Ruff.
- An offline wheel build from an isolated source copy verified identical
  packaged and source JSON bytes. The initial sandbox build hit a Windows
  temporary path issue. The build succeeded outside the sandbox.

## Limitations

The small English examples were authored for this feature. The evaluation
split was inspected during guard development, so these figures are diagnostic.
One-word descriptions can resemble identifiers. Mixed requests such as “find
similar tests for uploading images” can be labeled test discovery. Scores
are uncalibrated. Independent real-query evaluation and human acceptance are
pending. This experiment measures intent classification only. Manual browser
acceptance, Phase 8 human review and live explanation checks remain deferred.
