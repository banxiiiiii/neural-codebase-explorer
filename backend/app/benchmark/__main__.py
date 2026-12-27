import argparse
from pathlib import Path
from time import perf_counter

from app.benchmark.artifacts import load_corpus, load_queries, write_json
from app.benchmark.audit import audit
from app.benchmark.corpus import build_index, index_manifest, prepare
from app.benchmark.evaluation import evaluate, review_packet
from app.benchmark.runner import execute_run
from app.ml.embedding_service import JinaEmbedder, OfflineEmbedder
from app.retrieval.hybrid import HybridConfig

ROOT = Path(__file__).resolve().parents[3]


def main():
    parser = argparse.ArgumentParser(description="Pinned-source benchmark. Draft labels are never reported as human reviewed.")
    parser.add_argument("command", choices=("prepare", "index", "review", "audit", "run", "evaluate"))
    parser.add_argument("--corpus", type=Path, default=ROOT / "experiments/corpus.json")
    parser.add_argument("--dataset", type=Path, default=ROOT / "experiments/dataset.jsonl")
    parser.add_argument("--workspace", type=Path, default=ROOT / ".local/benchmark/workspace")
    parser.add_argument("--index-dir", type=Path)
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--backend", choices=("offline", "jina"), default="jina")
    parser.add_argument("--cache-folder", type=Path, default=ROOT / ".local/models")
    parser.add_argument("--allow-download", action="store_true")
    parser.add_argument("--include-drafts", action="store_true")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--dense-candidates", type=int, default=50)
    parser.add_argument("--lexical-candidates", type=int, default=50)
    parser.add_argument("--rrf-k", type=int, default=60)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("threads must be positive")
    workspace = args.workspace.resolve()
    corpus = load_corpus(args.corpus) if args.command in {"prepare", "index", "run", "audit"} else None
    index = args.index_dir.resolve() if args.index_dir else None
    if args.command == "prepare":
        if index is None:
            parser.error("prepare needs --index-dir")
        prepare(corpus, workspace, index)
        return
    queries = load_queries(args.dataset) if args.command in {"review", "run", "evaluate", "audit"} else None
    if args.command == "audit":
        if index is None or args.output is None:
            parser.error("audit needs --index-dir and --output")
        result = audit(corpus, workspace, index, queries, args.output)
        print(f"Checked {result['judgments']} evidence ranges across {result['queries']} queries.")
        return
    if args.command == "review":
        if index is None or args.output is None:
            parser.error("review needs --index-dir and --output")
        review_packet(queries, index_manifest(index)["catalog"], args.output)
        return
    if args.command == "evaluate":
        if args.run_dir is None or args.output is None:
            parser.error("evaluate needs --run-dir and --output")
        evaluate(args.run_dir, queries, args.output, include_drafts=args.include_drafts)
        return
    if index is None:
        parser.error("index/run needs --index-dir")
    if args.command == "run" and any(q.review.status == "draft" for q in queries) and not args.include_drafts:
        parser.error("Human review is pending. Use --include-drafts only for provisional runs.")
    if args.backend == "jina":
        import torch
        torch.set_num_threads(args.threads)
        encoder = JinaEmbedder(cache_folder=args.cache_folder.resolve(), local_files_only=not args.allow_download)
        start = perf_counter()
        encoder.load()
        load_seconds = perf_counter() - start
    else:
        encoder, load_seconds = OfflineEmbedder(), 0.0
    if args.command == "index":
        if args.prepared is None:
            parser.error("index needs --prepared captured index")
        result = build_index(corpus, workspace, index, encoder, prepared=args.prepared.resolve())
        result.update(model_load_seconds=load_seconds, configured_threads=args.threads,
                      backend=args.backend, model_download_permitted=args.allow_download,
                      final_document_batch_size=getattr(encoder, "batch_size", None))
        write_json(index / "benchmark-index.json", result)
    else:
        if args.output is None:
            parser.error("run needs --output")
        execute_run(corpus, workspace, index, queries, encoder, args.output,
                    repeats=args.repeats, include_drafts=args.include_drafts,
                    hybrid=HybridConfig(args.dense_candidates, args.lexical_candidates, args.rrf_k))


if __name__ == "__main__":
    main()
