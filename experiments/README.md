# Reproducible retrieval benchmark

Scope requested by the user: **60 queries across 3 public Python repositories**.
The corpus commits and judgments are versioned here. Human review was explicitly
deferred by the user on 2026-11-29 until the system is built and integrated.
Continue development without waiting for review; keep all 60 judgments as drafts.
Review belongs to final acceptance (Phase 11). Imported source, model
weights, SQLite/Qdrant stores, and temporary archives stay under ignored `.local/`.

**Labels are assistant-authored drafts awaiting human review.** Their source
targets were inspected, but no human approval has been invented. Draft scores are
diagnostic measurements, not the proposal's human-verified final benchmark.

## Inputs and review

- `corpus.json` pins itsdangerous, schedule, and MarkupSafe to full Git SHAs.
- `query-drafts.json` preserves the original authored seed definitions.
- `dataset.jsonl` is the source of truth for queries, symbol IDs, graded judgments,
  inclusive evidence ranges, dev/test split, and review records.
- `review.md` links every judgment to exact source at its pinned commit.

There are 20 queries per repository, 12 per category (behavioral, conceptual,
exact-symbol, configuration, navigation), and 18 development / 42 intended test
queries. Configuration includes API parameter/formatting configuration. Splits are
query-level; symbols may overlap. Seeds and splits were fixed before query retrieval.
The existing Phase 7 retrieval parameters are unchanged; no test-based tuning is
performed. Navigation judgments can include multiple valid primary/support symbols.

A human should review the source links, ambiguity, missing valid answers, and grades.
Grades 1–3 mean increasingly strong relevance; unjudged symbols count as zero.
Set a record's `review.status` to `approved` or `rejected`, add the human's name to
`review.reviewer`, and supply an ISO date in `review.reviewed_at`. Do not approve
mechanically. A second reviewer should check ambiguous records. Review source
before looking at predictions to reduce outcome-driven labeling.

The seed resolver only generates new draft files and refuses to overwrite existing
datasets. Human edits belong in `dataset.jsonl`; regenerating seeds does not preserve
review decisions. Changed questions/splits require new retrieval predictions;
review/qrel corrections can rescore existing predictions with new judgment hashes.

## One reproduction procedure

Use the backend development/model environment from README and the cached model
setup in `docs/embedding-validation.md`. From `backend/`:

```sh
# New paths are required: no existing index/report directories are overwritten.
python -m app.benchmark prepare \
  --index-dir ../.local/benchmark/workspace/prepared

# Cached model assets only by default. Add --allow-download only intentionally.
python -m app.benchmark index --backend jina --threads 4 \
  --prepared ../.local/benchmark/workspace/prepared \
  --index-dir ../.local/benchmark/workspace/jina-index

python -m app.benchmark review \
  --index-dir ../.local/benchmark/workspace/prepared --output ../.local/benchmark/review.md

# Provisional diagnostics, while human review is pending:
python -m app.benchmark run --backend jina --threads 4 --repeats 3 \
  --index-dir ../.local/benchmark/workspace/jina-index \
  --output ../.local/benchmark/reproduced-jina --include-drafts
```

On Windows, prepend the project environment's Python path and set `HF_HOME`,
`SENTENCE_TRANSFORMERS_HOME`, `HF_HUB_OFFLINE=1`, and `OMP_NUM_THREADS=4` as described
in the phase report. Model downloads remain opt-in. `prepare` needs network access
to the fixed GitHub commits; indexing/retrieval replay completed captures offline.
Three independent server-style snapshots are used, so every mode sees identical
source, chunks, symbols, and scope. No imported module, build, hook, or setup script
is executed.

After human review, rescore without inference:

```sh
python -m app.benchmark evaluate \
  --run-dir ../experiments/results/provisional-jina \
  --output ../experiments/results/reviewed
```

This refuses remaining draft queries. To regenerate the provisional table exactly
from saved predictions and original labels, use `--dataset` pointing at that run's
`dataset.jsonl`, pass `--include-drafts`, and choose a fresh `--output` directory.
The resulting comparison table is deterministic because timing samples are saved.

The supplied measured artifacts are in
[results/provisional-jina](results/provisional-jina/evaluation/comparison.md).
[corpus-preparation.json](corpus-preparation.json) records the original capture
catalog/provenance. Do not replace the supplied measurements when reproducing;
the commands above write a new ignored run directory.

## Methods, artifacts, and limits

- Production chunker, worker publication, embedding adapter, dense/BM25/RRF, result
  grouping, SQLite, and Qdrant are reused. A benchmark-only adapter reads private
  validated GitHub archive output; it never accepts arbitrary worktrees. This
  portable capture does **not** certify the production POSIX descriptor scanner.
- Each run saves query/label snapshots, full configuration, model revision,
  tokenizer/fusion/chunk versions, source hashes/catalog, runtime/package/hardware
  details, predictions, timing samples, per-query/grouped metrics, and failure cases.
- Every prediction is checked against an exact captured source slice. Exported
  results contain references and code hashes, not third-party source excerpts.
- Recall@5, MRR@10, and graded nDCG@10 are macro-averaged over the same judgments.
  All modes retrieve ten grouped symbols. Duplicate displayed symbols and missing,
  duplicated, corrupted, or cross-snapshot prediction records are rejected.
- Latency is serial warm core retrieval, including independent query inference
  for dense/hybrid, excluding HTTP. Each repository/mode is warmed once. Three
  samples per query/mode are saved; p95 uses nearest rank. These measurements are
  hardware/load dependent and are not claims about UI latency.
- Index timing includes parsing, document embedding, lexical construction, durable
  publication, and capture replay; source acquisition and model loading are separate.
  Embedding throughput and closed SQLite/Qdrant store size are recorded.
- Tests, docs Python, and setup files that pass the ordinary capture rules remain
  in the corpus. C extension code is not indexed. This is a small-library benchmark,
  not a representative sample of all Python development.
- Unjudged alternatives, source-derived query wording, symbol overlap, related
  Pallets projects, and 42 draft test queries limit generalization. Do not claim
  superiority until judgments and methodology have human review.

Run the README checks plus `python -m pytest tests/test_benchmark.py`. See
[Phase 8](../docs/phases/phase-08-benchmark.md) for actual progress and results.
