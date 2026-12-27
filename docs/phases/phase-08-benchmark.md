# Phase 8 — Reproducible retrieval benchmark

Date: 2026-11-29  
Owner: Codex  
State: Engineering and the measured provisional run are implemented. Human
judgment review is deferred until the system is built and integrated, by explicit
user request. This review does not block subsequent development phases. This is not a verified
human-labeled final benchmark.

**2026-12-27 delivery update** — Phase 11 used automated source verification and a
Codex evidence pass instead of requiring user review. One supporting judgment
was added to the working dataset and the saved predictions were rescored.
See the [audit and comparison](../../experiments/README.md#phase-11-source-audit-and-rescore).
The 60 query records remain drafts. This report preserves the original run.

**2026-12-19 review preparation** — The [Windows walkthrough](../../experiments/README.md#review-walkthrough)
explains how to check source evidence and record decisions. The working dataset
still has 20 drafts per repository, 60 total. No human decisions have been
recorded. Saved predictions and provisional scores are unchanged.

## Focus and agreed scope

Build a reproducible comparison of BM25, pretrained dense, and hybrid over exactly
the same pinned Python corpus, queries, and symbol judgments. The user selected
**60 queries across 3 repositories**, then chose **“Review later; keep results
provisional.”** All 60 review records remain drafts with no invented reviewer.
The proposal's Section 10 human-verification requirement remains an acceptance gate.

| Repository | Pinned Git SHA | Python files | Chunks | Symbols |
| --- | --- | ---: | ---: | ---: |
| itsdangerous | `672971d66a2ef9f85151e53283113f33d642dabd` | 15 | 191 | 181 |
| schedule | `82a43db1b938d8fdf60103bd41f329e06c8d3651` | 4 | 223 | 193 |
| MarkupSafe | `4e111271b1494995708a9e878a10829b5e10c7ba` | 12 | 142 | 139 |

The captured corpus totals 31 files, 556 chunks, 513 symbols, and 199,522 UTF-8
source bytes. Parser reports contain no findings for these captures. Scanner
reports retain hidden/non-Python exclusions. Normal Python budgets apply; accepted tests, docs Python,
and setup files remain in scope. C extension code is not indexed or executed.

## Implementation and modular boundaries

| Module/artifact | Responsibility |
| --- | --- |
| `app/benchmark/models.py` | Validated pinned corpus, query, graded symbol evidence, split and review records |
| `capture.py` | Benchmark-only portable capture of private validated GitHub archive output; rejects arbitrary worktrees |
| `corpus.py` | Fixed-commit acquisition, production worker/storage preparation, completed-capture replay, measured indexing, source/symbol catalog |
| `artifacts.py` | Deterministic fingerprints, strict JSON output, dataset loading, hardware/packages/code-file hashes |
| `drafts.py` | Resolve authored seeds to exact captured symbol IDs/ranges; never invent human approval or overwrite an existing dataset |
| `runner.py` | Same-snapshot retrieval across all three modes, warm timed repetitions, exact source validation, prediction and run manifests |
| `metrics.py` | Symbol-level Recall@5, MRR@10, graded nDCG@10, macro averages, saved-sample latency percentiles |
| `evaluation.py` | Review gate, prediction/catalog/digest validation, split/repo/category breakdowns, failure rows, deterministic table regeneration |
| `__main__.py` | Separate `prepare`, `index`, `review`, `run`, and `evaluate` commands |
| `experiments/` | Pinned inputs, authored seeds, resolved labels/review packet, capture provenance, measured artifacts |

The internal Git importer accepts an optional full commit SHA for benchmark
preparation, skipping HEAD lookup. Public import HTTP behavior still uses default
branches; no Section 6 or frontend wire fields changed. Source archives retain
the existing public-address pinning, redirect/path/byte limits and Git blob checks.
Imported Python, tests, setup scripts, hooks, and build code are treated as data.

Native Windows cannot run the application's POSIX descriptor scanner. The benchmark
therefore uses an explicitly separate adapter restricted to the importer's private,
validated materialization. It shares the Python filtering and budgets but does not
certify production POSIX filesystem protections. Source capture and every index
stay inside the configured ignored benchmark workspace. Pretrained indexing replays
completed captures through the production worker, chunker, encoder, publication,
SQLite, and Qdrant modules; retrieval uses their existing dense/BM25/RRF implementations.

Each result is checked against an exact one-based inclusive captured source slice.
Exported predictions contain original source references and code hashes, not copied
third-party snippets. Catalogs bind commits, file hashes, symbol evidence, chunks,
and index versions. Failed/incomplete runs cannot be evaluated as completed runs.

## Dataset and review discipline

The 60 assistant-authored queries contain 20 per repository, 12 per category, and
18 development / 42 intended test queries. Categories are behavioral, conceptual,
exact-symbol, configuration, and navigation; configuration includes API parameter
and formatting options. Some navigation tasks credit multiple primary/support
symbols. Grades are 1–3; unjudged symbols receive zero relevance. Splits are
query-level and can share relevant symbols.

Queries, targets, and splits were frozen before query retrieval. The Phase 7
candidate windows/k and Phase 6 tokenizer/BM25 settings were not tuned on results.
Labels were source-inspected by the assistant, which is not human verification.
Overload implementation targets are disambiguated by source start line. Ambiguous
class/method/test alternatives must still be reviewed by a human.

`experiments/review.md` provides commit-pinned evidence links and rationales. Named
reviewer/date fields are required for approval/rejection. Default scoring refuses
drafts; the measured run explicitly enabled `--include-drafts` and is marked
`PROVISIONAL_DRAFT_LABELS` in metadata and tables. The user deferred review, so no
live judgment was approved. Synthetic reviewer records exist only in original
unit fixtures to test the gate.

## Measured provisional results

See the [full table](../../experiments/results/provisional-jina/evaluation/comparison.md),
[raw predictions](../../experiments/results/provisional-jina/predictions.jsonl),
[metrics and grouped breakdowns](../../experiments/results/provisional-jina/evaluation/metrics.json),
and [failure inspection](../../experiments/results/provisional-jina/evaluation/failure-notes.md).
These are measurements against draft labels, not final relevance findings.

| Mode | Draft Recall@5 | Draft MRR@10 | Draft nDCG@10 | Warm p50 ms | Warm p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | 0.6500 | 0.5008 | 0.5489 | 0.36 | 0.60 |
| Jina dense | 0.7861 | 0.6855 | 0.7295 | 171.73 | 194.81 |
| Hybrid | 0.8250 | 0.7036 | 0.7329 | 170.66 | 196.97 |

All 180 query/mode records contain three warm samples (540 samples total), with
one warm-up per repository/mode. Dense and hybrid each encode independently inside
their timer; BM25 has no inference. Timing excludes HTTP/UI, uses serial core
retrieval, median p50, and nearest-rank p95. No throughput/quality advantage is
claimed from these draft measurements. In the intended test split, dense nDCG@10
is 0.7189 and hybrid is 0.7156; the run does not support a blanket improvement claim.

Cached model: `jinaai/jina-code-embeddings-0.5b`, revision
`4db235132dafbe56a8b9c5f59b59795ecf58a4a7`, CPU float32/SDPA, last-token pooling,
896 dimensions, 2,048-token cap, four Torch threads. Recorded hardware is Windows,
Python 3.13.17, Intel64 Family 6 Model 186 Stepping 2, 14 physical / 20 logical cores
and about 16.79 GB total system RAM. Exact package/runtime details and source-code hashes
are saved in the run metadata. Model loading took 5.29 seconds from existing cache;
no pretrained downloads were permitted.

| Repository | Warm indexing seconds | Document encoding seconds | Documents/second |
| --- | ---: | ---: | ---: |
| itsdangerous | 183.83 | 183.07 | 1.043 |
| schedule | 304.47 | 303.62 | 0.734 |
| MarkupSafe | 84.50 | 84.02 | 1.690 |

Warm indexing totals 572.79 seconds, including capture replay, parsing, encoding,
lexical construction, publication, and polling overhead. Git acquisition is part
of the separate preparation artifact. The closed SQLite/Qdrant store measured
6,911,500 bytes before writing its benchmark manifest. Document batch size was
configured at four; this launched run did not retain the final effective batch
size if automatic OOM reduction occurred. The CLI now records it on future runs.
Indexing overlapped light documentation/file activity and a brief offline pipeline
smoke; this is not an isolated hardware laboratory measurement. Full regression
tests ran after query timing finished.

## Reproduction and verification

The [experiment README](../../experiments/README.md) contains one full procedure
using fresh ignored index/report paths. It also explains rescoring saved predictions
without source downloads or inference. Model loading defaults to local cache;
downloads require `--allow-download`. The actual model commands set `HF_HOME` and
`SENTENCE_TRANSFORMERS_HOME` to existing `.local` caches, `HF_HUB_OFFLINE=1`, and
`OMP_NUM_THREADS=4`. Corpus, model/configuration, policies, input/output digests,
hardware, timing samples, and failure rows are preserved.

The comparison table was regenerated from saved predictions/labels and compared
byte-for-byte: identical. No query inference was repeated to regenerate it.

| Check | Actual outcome |
| --- | --- |
| Pinned corpus acquisition/preparation | All 3 exact commits captured and persisted |
| Pretrained benchmark indexing | All 556 chunks encoded/persisted using cached Jina |
| Measured retrieval/evaluation | 60 queries × 3 modes × 3 timed repeats; all source checks passed |
| Benchmark tests | 18 passed |
| Full ordinary backend suite | 246 passed, 11 skipped, 2 deselected |
| Ruff | Passed |
| Cached pretrained regressions | 2 passed; no downloads |
| Frontend tests/build | 18 passed; production build and TypeScript checks passed |

The benchmark tests use small original archives and injected encoders/transports.
They verify metric formulas/cutoffs/percentiles, grade and review validation, exact
pinned imports without HEAD, private capture boundaries, snapshot replay, draft
gating before inference, complete three-mode artifacts, rejected corruption/stale
source/changed queries, failure states, source-only report regeneration, and safe
draft generation. A regression also exposed a Windows timer callback firing just
before the monotonic deadline check: transport now records the timer event so an
aborted stream is consistently classified as a timeout. The existing timeout test
was preserved rather than weakened.

## Remaining acceptance and continuation

Human review is explicitly deferred by the user until final acceptance, after
system build and integration (Phase 11). Continue subsequent development phases
without waiting for review or requesting it again during feature work. Until reviewed, the final
human-verified benchmark acceptance criterion remains pending and all reported
retrieval metrics remain provisional. Review missing valid class/method/test
answers and ambiguity without outcome-driven tuning, then approve/correct labels
and rescore. Query/split changes require fresh retrieval; qrel/review-only changes
can reuse predictions with new judgment hashes. Rejected queries reduce reported
coverage and may need replacements to retain the requested 60-query target.

The ordinary suite still skips production POSIX-dependent checks and opt-in live
smokes; browser acceptance remains deferred. Public-source acquisition succeeded
in preparation but does not certify the app's native Windows scanner. Existing
Starlette/httpx deprecation warnings remain. Small related public libraries,
source-derived wording, query-level symbol overlap, unjudged alternatives, and
possible pretrained exposure limit generalization. No model-superiority claim is
made. Optional explanations and final integration/delivery remain later increments.
