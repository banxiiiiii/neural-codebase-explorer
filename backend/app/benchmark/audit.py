"""Audit benchmark evidence against a completed capture without judging relevance."""

from collections import Counter
from pathlib import Path

from app.benchmark.artifacts import digest, write_json
from app.benchmark.corpus import catalog, index_manifest, read_snapshots
from app.benchmark.evaluation import validate_judgments
from app.benchmark.models import CorpusSpec, QueryRecord
from app.ingestion.splitting import source_text


def audit(
    corpus: CorpusSpec,
    workspace: Path,
    index: Path,
    queries: list[QueryRecord],
    output: Path,
) -> dict:
    snapshots = read_snapshots(index, workspace, corpus)
    current_catalog = catalog(corpus, snapshots)
    if current_catalog != index_manifest(index)["catalog"]:
        raise ValueError("Benchmark index/source catalog changed")
    validate_judgments(queries, current_catalog)

    dev_targets = {
        (query.repo_id, target.symbol_id)
        for query in queries if query.split == "dev"
        for target in query.relevant_symbols
    }
    names_by_repo = {
        repo_id: Counter((symbol["file_path"], symbol["symbol_name"]) for symbol in repo["symbols"])
        for repo_id, repo in current_catalog["repositories"].items()
    }
    findings = []
    for query in queries:
        same_name = names_by_repo[query.repo_id]
        collisions = [
            target.symbol_id for target in query.relevant_symbols
            if same_name[target.file_path, target.symbol_name] > 1
        ]
        overlap = [
            target.symbol_id for target in query.relevant_symbols
            if query.split == "test" and (query.repo_id, target.symbol_id) in dev_targets
        ]
        if collisions or overlap:
            findings.append({
                "query_id": query.query_id,
                "same_file_name_collisions": collisions,
                "dev_target_overlap": overlap,
            })

    for repo_id, snapshot in snapshots.items():
        lines_by_path = {path: text.split("\n") for path, text in snapshot.files.items()}
        for chunk in snapshot.dense.chunks:
            lines = lines_by_path[chunk.file_path]
            if (
                not 1 <= chunk.start_line <= chunk.end_line <= len(lines)
                or source_text(lines, chunk.start_line, chunk.end_line) != chunk.code
            ):
                raise ValueError(
                    f"Chunk evidence differs from captured source for {repo_id}/{chunk.chunk_id}"
                )

    result = {
        "schema_version": 1,
        "method": "automated_source_integrity",
        "corpus_fingerprint": current_catalog["corpus_fingerprint"],
        "judgments_fingerprint": digest([query.model_dump() for query in queries]),
        "queries": len(queries),
        "judgments": sum(len(query.relevant_symbols) for query in queries),
        "verified_chunks": sum(len(snapshot.dense.chunks) for snapshot in snapshots.values()),
        "query_splits": dict(Counter(query.split for query in queries)),
        "query_categories": dict(Counter(query.category for query in queries)),
        "review_counts": dict(Counter(query.review.status for query in queries)),
        "findings": findings,
    }
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "audit.json", result)
    return result
