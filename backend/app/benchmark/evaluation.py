import json
import math
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from app.benchmark.artifacts import digest, file_digest, query_fingerprint, write_json
from app.benchmark.metrics import query_metrics, summarize

MODES = ("lexical", "dense", "hybrid")


def validate_judgments(queries, catalog):
    for query in queries:
        repository = catalog["repositories"].get(query.repo_id)
        if repository is None:
            raise ValueError(f"Unknown benchmark repository: {query.repo_id}")
        symbols = {item["symbol_id"]: item for item in repository["symbols"]}
        for relevance in query.relevant_symbols:
            target = symbols.get(relevance.symbol_id)
            if target is None or any(getattr(relevance, field) != target[field] for field in (
                "file_path", "symbol_name", "start_line", "end_line",
            )):
                raise ValueError(f"Unresolved or stale relevance evidence for {query.query_id}")


def review_packet(queries, catalog, destination: Path):
    validate_judgments(queries, catalog)
    lines = ["# Benchmark relevance review", "", "These are assistant-authored draft judgments, not human-verified labels.",
             "Review source, ambiguity, missing valid answers, grades, and dev/test assignment before approving.",
             "Record a human reviewer and date in dataset.jsonl; do not tune against held-out results.", ""]
    for query in queries:
        repository = catalog["repositories"][query.repo_id]
        lines.extend([f"## {query.query_id} · {query.repo_id} · {query.split} · {query.category}", "",
                      query.query, "", f"Review status: **{query.review.status}**", ""])
        for target in query.relevant_symbols:
            link = (repository["source"] + "/blob/" + repository["commit_sha"] + "/"
                    + quote(target.file_path, safe="/") + f"#L{target.start_line}-L{target.end_line}")
            lines.append(f"- Grade {target.grade}: [{target.symbol_name}]({link}) — {target.rationale}")
        lines.append("")
    destination.write_text("\n".join(lines), encoding="utf-8")


def evaluate(run_directory: Path, queries, output: Path, *, include_drafts: bool = False):
    run = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    if run.get("status") != "completed" or run["queries_fingerprint"] != query_fingerprint(queries):
        raise ValueError("Predictions do not match the completed run's queries/splits")
    predictions_path = run_directory / "predictions.jsonl"
    if file_digest(predictions_path) != run["predictions_sha256"]:
        raise ValueError("Prediction digest mismatch")
    validate_judgments(queries, run["catalog"])
    active = [q for q in queries if q.review.status != "rejected"]
    drafts = [q for q in active if q.review.status == "draft"]
    if drafts and not include_drafts:
        raise ValueError("Human review is pending. Review the packet or explicitly request provisional draft evaluation.")
    if not active:
        raise ValueError("No non-rejected queries remain")
    predictions = [json.loads(line) for line in predictions_path.read_text(encoding="utf-8").splitlines()]
    by_key = {}
    known = {query.query_id: query for query in queries}
    for prediction in predictions:
        query = known.get(prediction["query_id"])
        key = prediction["query_id"], prediction["mode"]
        if (query is None or prediction["mode"] not in MODES or key in by_key
                or prediction["repo_id"] != query.repo_id):
            raise ValueError("Unexpected, duplicate, or cross-repository prediction")
        repository = run["catalog"]["repositories"][query.repo_id]
        if (prediction["index_version"] != repository["index_version"]
                or prediction["commit_sha"] != repository["commit_sha"]):
            raise ValueError("Predictions mix source versions")
        if (len(prediction["results"]) > run["policy"]["top_k"]
                or len({hit["symbol_id"] for hit in prediction["results"]}) != len(prediction["results"])
                or len(prediction["latency_ms"]) != run["policy"]["repeats"]):
            raise ValueError("Prediction count, grouped symbols, or timing repetitions are invalid")
        symbols = {item["symbol_id"]: item for item in repository["symbols"]}
        for hit in prediction["results"]:
            symbol = symbols.get(hit["symbol_id"])
            if symbol is None or not any(
                hit["chunk_id"] == chunk["chunk_id"] and hit["start_line"] == chunk["start_line"]
                and hit["end_line"] == chunk["end_line"] and hit["code_sha256"] == chunk["code_sha256"]
                for chunk in symbol["chunks"]
            ) or hit["file_path"] != symbol["file_path"] or hit["symbol_name"] != symbol["symbol_name"]:
                raise ValueError("Prediction points outside its captured chunk catalog")
            if not isinstance(hit["score"], (int, float)) or not math.isfinite(hit["score"]):
                raise ValueError("Prediction scores must be finite")
        by_key[key] = prediction
    if set(by_key) != {(q.query_id, mode) for q in queries for mode in MODES}:
        raise ValueError("Predictions must contain every query/mode exactly once")
    rows = []
    for query in active:
        for mode in MODES:
            prediction = by_key[(query.query_id, mode)]
            rows.append({"query_id": query.query_id, "repo_id": query.repo_id,
                         "category": query.category, "split": query.split, "mode": mode,
                         "latency_ms": prediction["latency_ms"],
                         **query_metrics([hit["symbol_id"] for hit in prediction["results"]],
                                         {label.symbol_id: label.grade for label in query.relevant_symbols})})
    summaries = {mode: summarize([row for row in rows if row["mode"] == mode]) for mode in MODES}
    groups = {}
    for field in ("split", "repo_id", "category"):
        groups[field] = {value: {mode: summarize([row for row in rows if row[field] == value and row["mode"] == mode])
                                 for mode in MODES} for value in sorted({row[field] for row in rows})}
    result = {"schema_version": 1, "label_status": "PROVISIONAL_DRAFT_LABELS" if drafts else "HUMAN_REVIEWED",
              "encoder_kind": "pretrained_jina" if run["embedding"]["model_id"] == "jinaai/jina-code-embeddings-0.5b" else "offline_or_injected",
              "review_counts": dict(Counter(q.review.status for q in queries)),
              "judgments_fingerprint": digest([q.model_dump() for q in queries]),
              "run_fingerprint": file_digest(run_directory / "run.json"),
              "summary": summaries, "groups": groups, "per_query": rows,
              "measurements": run["index_measurements"], "environment": run["environment"],
              "policy": run["policy"], "embedding": run["embedding"]}
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "metrics.json", result)
    failures = [row for row in rows if row["recall_at_5"] < 1 or row["mrr_at_10"] < 1]
    write_json(output / "failure-cases.json", failures)
    lines = ["# Retrieval comparison", "", f"**{result['label_status']}**", "",
             "Draft-label scores are diagnostic only; no human-verified benchmark claim is made." if drafts
             else "Scores use the recorded human-review judgments; review scope and limitations remain in the dataset.",
             "", f"Encoder: `{run['embedding']['model_id']}` at `{run['embedding']['revision']}`.",
             "Offline/injected encoders are pipeline checks, not a pretrained semantic benchmark." if result["encoder_kind"] != "pretrained_jina" else "Pretrained Jina inference used the recorded model configuration.",
             "", "Macro averages over the same symbol judgments. Latency is warm core retrieval, including query encoding for dense/hybrid; HTTP is excluded.", "",
             "| Split | Mode | Queries | Recall@5 | MRR@10 | nDCG@10 | p50 ms | p95 ms |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for split, values in {"all": summaries, **groups["split"]}.items():
        for mode, summary in values.items():
            lines.append(f"| {split} | {mode} | {summary['queries']} | {summary['recall_at_5']:.4f} | "
                         f"{summary['mrr_at_10']:.4f} | {summary['ndcg_at_10']:.4f} | "
                         f"{summary['latency_p50_ms']:.2f} | {summary['latency_p95_ms']:.2f} |")
    (output / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result
