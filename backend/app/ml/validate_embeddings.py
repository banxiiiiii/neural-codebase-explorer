"""Opt-in, reproducible fixture feasibility probe; not the Phase 8 benchmark."""

import argparse
import hashlib
import json
import math
import platform
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from statistics import median
from threading import Event, Thread
from time import perf_counter

from app.ingestion.chunker import CHUNKING_VERSION, chunk_python
from app.ml.embedding_service import JinaEmbedder
from app.retrieval.dense import DenseIndex

ROOT = Path(__file__).resolve().parents[3]
PROBES = (
    ("Where do we normalize inputs before forecasting?", "normalize_inputs"),
    ("Which routine rescales observations using the training statistics?", "normalize_inputs"),
    ("Where is the average of transformed observations used to estimate the next value?",
     "Forecast.predict"),
    ("Which helper builds a labeled count message?", "format_summary"),
    ("Where is whitespace removed from a title and its letters capitalized?", "Report.heading"),
)


def cache_size(folder: Path) -> int:
    # Resolve symlinks so a blob and its snapshot link count as one payload.
    files = {path.resolve() for path in folder.rglob("*") if path.is_file()}
    return sum(path.stat().st_size for path in files)


def run_validation(cache_folder: Path, *, allow_download: bool, repeats: int, threads: int) -> dict:
    import psutil
    import torch

    torch.set_num_threads(threads)
    embedder = JinaEmbedder(cache_folder=cache_folder, local_files_only=not allow_download)
    files = sorted((ROOT / "fixtures" / "sample_python_repo").glob("*.py"))
    if not files:
        raise ValueError("The original validation fixture is missing")
    manifest = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    chunks = [
        chunk
        for path in files
        for chunk in chunk_python(
            path.read_text(encoding="utf-8"), file_path=path.name,
            repo_id="validation", index_version="validation", commit_sha="snapshot:validation",
        )
    ]
    process = psutil.Process()
    baseline = process.memory_info().rss
    samples = [baseline]
    stop = Event()

    def sample_memory():
        while not stop.wait(0.02):
            samples.append(process.memory_info().rss)

    cache_before = cache_size(cache_folder)
    sampler = Thread(target=sample_memory, daemon=True)
    sampler.start()
    try:
        start = perf_counter()
        embedder.load()
        load_seconds = perf_counter() - start
        start = perf_counter()
        vectors = embedder.embed_documents([chunk.embedding_text for chunk in chunks])
        embedding_seconds = perf_counter() - start
        start = perf_counter()
        index = DenseIndex.build(chunks, vectors, embedder.config.dimension)
        build_seconds = perf_counter() - start
        # Warm query inference before timing repeated queries.
        embedder.embed_query(PROBES[0][0])
        probes = []
        latencies = []
        for query, expected in PROBES:
            timings = []
            for _ in range(repeats):
                start = perf_counter()
                hits = index.search(embedder.embed_query(query), top_k=3)
                timings.append((perf_counter() - start) * 1000)
            latencies.extend(timings)
            probes.append({
                "query": query, "expected_symbol": expected,
                "expected_in_top3": expected in {hit.symbol_name for hit in hits},
                "top1_correct": hits[0].symbol_name == expected,
                "latency_ms": timings,
                "results": [
                    {key: getattr(hit, key) for key in (
                        "symbol_name", "file_path", "start_line", "end_line", "score"
                    )}
                    for hit in hits
                ],
            })
    finally:
        samples.append(process.memory_info().rss)
        stop.set()
        sampler.join()

    latencies.sort()
    return {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "Original fixture feasibility probe; not a held-out retrieval benchmark",
        "embedding": asdict(embedder.config),
        "chunking_version": CHUNKING_VERSION,
        "fixture_sha256": manifest,
        "environment": {
            "os": platform.platform(), "python": platform.python_version(),
            "cpu": platform.processor(), "logical_cpus": psutil.cpu_count(),
            "physical_cpus": psutil.cpu_count(logical=False),
            "system_ram_bytes": psutil.virtual_memory().total,
            "torch_threads": torch.get_num_threads(), "torch_runtime": torch.__version__,
            "packages": {name: version(name) for name in (
                "torch", "sentence-transformers", "transformers", "numpy", "scipy",
                "scikit-learn", "tokenizers", "huggingface-hub", "regex", "psutil",
            )},
        },
        "measurements": {
            "load_seconds_including_uncached_download": load_seconds,
            "cache_bytes_before": cache_before, "cache_bytes_after": cache_size(cache_folder),
            "document_count": len(chunks), "document_embedding_seconds": embedding_seconds,
            "documents_per_second": len(chunks) / embedding_seconds,
            "dense_build_seconds": build_seconds, "effective_batch_size": embedder.batch_size,
            "query_repeats_per_probe": repeats,
            "warm_query_latency_p50_ms": median(latencies),
            "warm_query_latency_p95_ms": latencies[math.ceil(len(latencies) * 0.95) - 1],
            "baseline_process_rss_bytes": baseline,
            "peak_sampled_process_rss_bytes": max(samples),
            "memory_sampling_interval_seconds": 0.02,
        },
        "probes": probes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-download", action="store_true",
                        help="Explicitly permit downloading the pinned pretrained model")
    parser.add_argument("--cache-folder", type=Path, default=ROOT / ".local" / "models")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.repeats < 1 or args.threads < 1:
        parser.error("repeats and threads must be positive")
    result = run_validation(
        args.cache_folder.resolve(), allow_download=args.allow_download,
        repeats=args.repeats, threads=args.threads,
    )
    encoded = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")


if __name__ == "__main__":
    main()
