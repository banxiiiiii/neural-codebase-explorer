# Phase 2 — Validate pretrained semantic embeddings

Date: 2026-11-29  
Owner: Codex  
State: Verified complete for local CPU embedding feasibility.

## Focus

Prove that the optional pretrained encoder actually loads, produces valid vectors,
retrieves fixture behavior, and integrates with indexing/search/source APIs.
Measure resource use before adopting it more broadly. Keep model-specific loading
independent from ingestion, ranking, HTTP handling, and measurement tooling.

This phase does not establish retrieval quality on real repositories. That is the
held-out benchmark in Phase 8. It also does not complete the pending production
POSIX scanner checks or user-deferred browser acceptance from Phase 1.

## Implementation

### Encoder module

Updated `backend/app/ml/embedding_service.py`:

- Added an injected model factory so ordinary tests never need model packages,
  network access, or downloaded weights.
- Exposed explicit lazy `load()` for measuring loading separately from inference.
  Successful loads are reused; failed initialization is retryable.
- Added optional cache-folder and cache-only loading controls.
- Made CPU float32 and SDPA attention explicit. Retained the pinned Jina revision,
  safetensors-only weights, disabled remote code, task-specific prompts, left
  padding, and the 2,048-token CPU cap.
- Recorded dtype, device, attention, pooling, and normalization with the existing
  embedding configuration used by snapshot versioning. No HTTP schema changed.
- Empty batches return without loading. Output count, dimension, and finite values
  are validated before the adapter returns vectors.
- Out-of-memory errors reduce inference batch size from four toward one and retry
  the whole batch without dropping documents. Unrelated errors and failures at
  batch size one propagate. There is no silent offline-encoder fallback.

The pinned model files confirm 896 dimensions, last-token pooling, a final model
normalization layer, and the adapter's natural-language-to-code prompts. The
actual smoke test verifies runtime pooling, dtype, attention, padding, and token
truncation rather than relying solely on those files.

### Reproducible measurement module

Added `backend/app/ml/validate_embeddings.py`, invoked as:

```sh
python -m app.ml.validate_embeddings --allow-download --output ../.local/cold.json
python -m app.ml.validate_embeddings --output ../.local/warm.json
```

Downloads require explicit authorization through `--allow-download`; otherwise
loading is cache-only. The tool uses the original five-function Python fixture,
records source hashes, and measures model loading, document encoding, dense-index
building, repeated queries, cache size, and sampled process RSS. Hardware, package
versions, embedding configuration, and actual ranked results are saved as JSON.
The cache stays under ignored `.local/models/` by default.

The tool reads controlled fixture source as data and composes the existing chunker,
encoder, and dense index. It does not execute fixture code or implement another
production filesystem scanner. `psutil` is an optional `validation` dependency,
so ordinary application/test setup remains lightweight.

### Compatibility and setup

Initial inference failed because this host's Windows Application Control rejected
the newest regex, PyTorch, and SciPy native wheels. Tested an established package
set satisfying the model's requirements instead. No host security policy was
disabled or modified. Removed duplicate PyTorch package metadata from setup and
verified the final installation with `pip check`.

The working core versions are recorded in `backend/constraints-model-cpu.txt`:
PyTorch 2.7.1+cpu, Sentence Transformers 5.1.1, Transformers 4.53.3,
tokenizers 0.21.4, Hugging Face Hub 0.36.2, NumPy 2.2.6, SciPy 1.15.3,
scikit-learn 1.6.1, and regex 2024.11.6. These are tested core constraints, not a
complete transitive lock or a claim of compatibility with every platform.

[Embedding validation instructions](../embedding-validation.md) document the
installation, opt-in downloads, cached operation, configuration, and verification.
Model assets are approximately 988 MB of weights plus tokenizer/configuration
files. The model license is CC BY-NC 4.0; it was checked in the pinned model card.

## Module responsibilities

| Module | Responsibility | Verification boundary |
| --- | --- | --- |
| `ml/embedding_service.py` | Model configuration, load/reuse, encoding, output checks | Injected factories plus real-model smoke tests |
| `ml/validate_embeddings.py` | Fixture experiment, measurements, JSON report | Real empty-cache and offline cached runs |
| `ingestion/chunker.py` | Parse source into located chunks | Existing fixture tests; reused without modification |
| `retrieval/dense.py` | Validate/normalize vectors and rank results | Used by both fixture probe and real API integration |
| `workers/indexing_worker.py` | Jobs and snapshot publication | Real Jina indexed through worker with controlled source capture |
| `main.py` | HTTP search/error/source contracts | Query failure recovery and real-model API tests |

The encoder remains interchangeable through the existing `Embedder` protocol.
Model code does not depend on FastAPI, scanner internals, or frontend components.
Measurement code does not participate in production request handling.

## Actual measurements

Host: Windows 11, Python 3.13.17, Intel Family 6 Model 186 CPU, 14 physical /
20 logical cores, 16,785,870,848 bytes of system RAM. Each run explicitly used four
PyTorch threads. Five fixture chunks were indexed; five queries ran three times
each after a query warm-up.

| Measurement | Empty-cache run | Cached/offline run |
| --- | --- | --- |
| Model load, including download when needed | 87.82 s | 3.77 s |
| Cache payload after run | 992,557,189 bytes | 992,557,189 bytes; unchanged |
| Encode five documents | 0.840 s | 0.908 s |
| Document throughput | 5.95 chunks/s | 5.51 chunks/s |
| Dense index build | 0.59 ms | 0.62 ms |
| Warm query p50, embedding + ranking | 113.90 ms | 115.17 ms |
| Warm query p95, embedding + ranking | 169.68 ms | 243.65 ms |
| Peak sampled process RSS | 3,288,567,808 bytes | 3,261,267,968 bytes |
| Effective inference batch size | 4 | 4 |

Evidence: [empty-cache JSON](phase-02-cpu-cold.json) and
[cached/offline JSON](phase-02-cpu-warm.json). The second run used
`HF_HUB_OFFLINE=1` and did not authorize downloads. Measurements include model
loading/inference on this host; installed runtime package sizes are not included
in the model cache payload. Memory was sampled every 20 ms after importing
PyTorch, so these values are not guaranteed exact peaks.

Both runs ranked the expected symbol first for every fixture probe:

| Behavior queried | Expected and observed top result |
| --- | --- |
| Normalize inputs before forecasting | `normalize_inputs` |
| Rescale observations using training statistics | `normalize_inputs` |
| Average transformed observations to estimate the next value | `Forecast.predict` |
| Build a labeled count message | `format_summary` |
| Strip title whitespace and capitalize letters | `Report.heading` |

This is a small feasibility probe with obvious authored examples. Five correct
top results do not establish accuracy, outperforming BM25, or generalization to
large repositories. Large/long-input throughput, concurrency, and sustained memory
requirements remain subjects for later measurement.

## Verification performed

| Check | Actual result |
| --- | --- |
| Documented constrained installation | Passed |
| `python -m pip check` | No broken requirements |
| Empty-cache fixture probe with explicit download | Passed; saved JSON |
| Cached probe with `HF_HUB_OFFLINE=1` | Passed; cache size unchanged |
| `NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained -v` | 2 passed, 26 deselected |
| `python -m pytest -m 'not pretrained'` | 21 passed, 5 skipped, 2 deselected |
| `python -m ruff check .` | Passed |
| `npm test` | 3 passed |
| `npm run build` | Passed, including TypeScript checking |

The real-model tests check finite normalized 896-dimensional vectors, single/batch
consistency, runtime configuration, 2,048-token truncation, and fixture retrieval.
The second real-model test indexes controlled captured source through the worker,
issues a paraphrased query through HTTP, and opens matching snapshot source at
`forecast.py:1–5`. It does not certify the POSIX scanner.

Eleven new offline adapter tests exercise lazy loading, load reuse, correct
prompts/configuration, bad dimensions/counts/nonfinite vectors, failed loading and
retry, OOM batch reduction, minimum-batch failure, and invalid backend/batch input.
An additional API test confirms query-encoder errors return a safe HTTP 503 and
leave the active index/results intact after recovery.

The five skipped ordinary tests require the production POSIX scanner and remain
pending on Linux/macOS/WSL. They are not Phase 2 embedding failures. A pre-existing
Starlette/httpx deprecation warning remains. Backend TestClient/model execution
used the permitted unsandboxed tool path where native runtime/socket setup needed
it. Browser checks remain deferred to the user as requested.

## Decision and next increment

- [x] At least one pretrained backend runs locally with reproducible configuration.
- [x] Actual prompts, dimensions, normalization, pooling, batching, and token limits checked.
- [x] Initialization, inference, OOM, and API failure behavior checked.
- [x] Hardware, memory, download/cache size, throughput, and latency recorded.
- [x] Paraphrased behavior queries and matching source references checked.
- [x] Opt-in downloads and ordinary offline tests preserved.
- [x] Installation/configuration and per-phase evidence documented.

Retain Jina as an explicit optional semantic backend and retain the offline demo
default. Jina fits the available host for this fixture, so a smaller fallback is
not required for Phase 2. A future lower-memory deployment may need a separately
validated smaller encoder. Phase 8 measurements must guide retrieval-quality and
default-model decisions. Next planned implementation: Phase 3, persistent storage.
