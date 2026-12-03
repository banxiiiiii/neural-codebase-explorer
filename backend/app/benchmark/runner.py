import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from app.benchmark.artifacts import environment, file_digest, query_fingerprint, write_json
from app.benchmark.corpus import catalog, index_manifest, read_snapshots
from app.benchmark.evaluation import MODES, evaluate, validate_judgments
from app.ingestion.chunker import stable_hash
from app.ingestion.splitting import source_text
from app.retrieval.fusion import FUSION_VERSION
from app.retrieval.hybrid import HybridConfig, hybrid_search
from app.retrieval.lexical import K1, B
from app.retrieval.tokenization import LEXICAL_VERSION


def execute_run(corpus, workspace, index_directory, queries, encoder, output: Path,
                *, repeats=3, hybrid=None, include_drafts=False):
    if type(repeats) is not int or repeats < 1:
        raise ValueError("Query repetitions must be a positive integer")
    if any(q.review.status == "draft" for q in queries) and not include_drafts:
        raise ValueError("Human review is pending; use --include-drafts only for provisional measurements")
    policy = hybrid or HybridConfig()
    measurements = index_manifest(index_directory)
    if measurements["embedding"] != asdict(encoder.config):
        raise ValueError("Benchmark query encoder differs from the persisted document encoder")
    snapshots = read_snapshots(index_directory, workspace, corpus)
    current_catalog = catalog(corpus, snapshots)
    if current_catalog != measurements["catalog"]:
        raise ValueError("Benchmark index/source catalog changed")
    validate_judgments(queries, current_catalog)
    output.mkdir(parents=True, exist_ok=False)
    run = {"schema_version": 1, "status": "running", "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
           "queries_fingerprint": query_fingerprint(queries),
           "catalog": current_catalog, "embedding": asdict(encoder.config), "environment": environment(),
           "index_measurements": measurements, "policy": {
               "lexical_version": LEXICAL_VERSION, "bm25_k1": K1, "bm25_b": B,
               "fusion_version": FUSION_VERSION, "hybrid": asdict(policy), "top_k": 10,
               "repeats": repeats, "warmup": "one query per repository/mode before timing",
               "latency_scope": "serial warm core retrieval; includes query embedding for dense/hybrid; excludes HTTP",
           }}
    write_json(output / "run.json", run)
    (output / "dataset.jsonl").write_text("".join(q.model_dump_json() + "\n" for q in queries), encoding="utf-8")

    def retrieve(snapshot, query, mode):
        if mode == "lexical":
            return snapshot.lexical.search(query, 10)
        if not snapshot.dense.chunks:
            return []
        vector = encoder.embed_query(query)
        return (snapshot.dense.search(vector, 10) if mode == "dense" else
                hybrid_search(snapshot.dense, snapshot.lexical, vector, query, 10, policy))

    try:
        with (output / "predictions.jsonl").open("x", encoding="utf-8") as stream:
            warmed = set()
            for query in queries:
                snapshot = snapshots[query.repo_id]
                for mode in MODES:
                    if (query.repo_id, mode) not in warmed:
                        retrieve(snapshot, query.query, mode)
                        warmed.add((query.repo_id, mode))
                    timings, reference = [], None
                    for _ in range(repeats):
                        start = perf_counter()
                        hits = retrieve(snapshot, query.query, mode)
                        timings.append((perf_counter() - start) * 1000)
                        identifiers = [hit.chunk_id for hit in hits]
                        if reference is not None and reference != identifiers:
                            raise ValueError("Benchmark ranking changed between timed repetitions")
                        reference = identifiers
                    exported = []
                    for hit in hits:
                        code = source_text(snapshot.files[hit.file_path].split("\n"), hit.start_line, hit.end_line)
                        if hit.code != code or hit.commit_sha != snapshot.commit_sha:
                            raise ValueError("Benchmark prediction is not an exact captured source slice")
                        exported.append({key: getattr(hit, key) for key in (
                            "chunk_id", "symbol_id", "symbol_name", "file_path", "start_line", "end_line", "score",
                        )} | {"code_sha256": stable_hash(code)})
                    stream.write(json.dumps({"query_id": query.query_id, "repo_id": query.repo_id,
                                             "mode": mode, "index_version": snapshot.version,
                                             "commit_sha": snapshot.commit_sha, "results": exported,
                                             "latency_ms": timings}, allow_nan=False) + "\n")
                print(f"Measured {query.query_id}", flush=True)
        run.update(status="completed", predictions_sha256=file_digest(output / "predictions.jsonl"))
        write_json(output / "run.json", run)
    except BaseException as exc:
        run.update(status="failed", error_type=type(exc).__name__)
        write_json(output / "run.json", run)
        raise
    return evaluate(output, queries, output / "evaluation", include_drafts=include_drafts)
