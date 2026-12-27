import json
import math
from pathlib import Path

import pytest
from test_git_import import SHA, URL, Transport

from app.benchmark.artifacts import file_digest, load_queries, write_json
from app.benchmark.audit import audit
from app.benchmark.capture import capture_archive
from app.benchmark.corpus import build_index
from app.benchmark.evaluation import evaluate
from app.benchmark.metrics import query_metrics, summarize
from app.benchmark.models import CorpusSpec, QueryRecord, Review
from app.benchmark.runner import execute_run
from app.ingestion.file_scanner import ImportProblem
from app.ingestion.git_manager import GithubImporter
from app.ml.embedding_service import OfflineEmbedder


def test_metrics_match_hand_computed_graded_relevance_and_cutoffs():
    grades = {"a": 3, "b": 2, "c": 1}
    actual = query_metrics(["unjudged", "b", "a"], grades)
    ideal = 7 + 3 / math.log2(3) + 1 / math.log2(4)
    assert actual == pytest.approx({"recall_at_5": 2 / 3, "mrr_at_10": 1 / 2,
                                    "ndcg_at_10": (3 / math.log2(3) + 7 / math.log2(4)) / ideal})
    assert query_metrics(["a", "b", "c"], grades) == {"recall_at_5": 1, "mrr_at_10": 1, "ndcg_at_10": 1}
    assert query_metrics([], grades) == {"recall_at_5": 0, "mrr_at_10": 0, "ndcg_at_10": 0}
    ranked = [f"other-{number}" for number in range(11)]
    ranked[5], ranked[10] = "a", "b"
    actual = query_metrics(ranked, {"a": 1, "b": 1})
    assert actual["recall_at_5"] == 0 and actual["mrr_at_10"] == 1 / 6
    assert actual["ndcg_at_10"] == pytest.approx((1 / math.log2(7)) / (1 + 1 / math.log2(3)))


@pytest.mark.parametrize("ranked,grades", [(["a", "a"], {"a": 1}), ([], {}),
                                          ([], {"a": 0}), ([], {"a": 1.5})])
def test_metrics_reject_duplicate_symbols_or_invalid_relevance(ranked, grades):
    with pytest.raises(ValueError):
        query_metrics(ranked, grades)


def test_macro_averages_and_nearest_rank_latency_percentiles():
    result = summarize([
        {"recall_at_5": 1, "mrr_at_10": 1, "ndcg_at_10": 1, "latency_ms": list(range(1, 11))},
        {"recall_at_5": 0, "mrr_at_10": 0, "ndcg_at_10": 0, "latency_ms": list(range(11, 21))},
    ])
    assert result == {"queries": 2, "recall_at_5": .5, "mrr_at_10": .5, "ndcg_at_10": .5,
                      "latency_p50_ms": 10.5, "latency_p95_ms": 19}


@pytest.mark.parametrize("review", [
    {"status": "approved"}, {"status": "approved", "reviewer": "fixture", "reviewed_at": "2026-99-99"},
    {"status": "rejected", "reviewer": " ", "reviewed_at": "2026-11-29"},
])
def test_review_cannot_be_approved_without_a_valid_review_record(review):
    with pytest.raises(ValueError):
        Review(**review)


def test_pinned_import_skips_head_lookup_and_preserves_commit(tmp_path):
    transport = Transport()
    with GithubImporter(transport=transport).prepare(tmp_path, URL, commit_sha=SHA) as captured:
        assert captured.commit_sha == SHA
    assert not any("/commits/HEAD" in url for url, _ in transport.calls)
    assert transport.calls[0][0].endswith("/tarball/" + SHA)


def test_archive_adapter_cannot_capture_arbitrary_worktrees(tmp_path):
    repo = tmp_path / "ordinary"
    repo.mkdir()
    (repo / "payload.py").write_text("raise RuntimeError('never execute')\n", encoding="utf-8")
    with pytest.raises(ImportProblem, match="private validated"):
        capture_archive(tmp_path, repo)


@pytest.fixture
def benchmark(tmp_path, monkeypatch):
    from app.benchmark import corpus as corpus_module

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    corpus = CorpusSpec(name="original-test", repositories=[{
        "repo_id": "fixture", "source": URL, "commit_sha": SHA,
    }])
    monkeypatch.setattr(corpus_module, "GithubImporter", lambda: GithubImporter(transport=Transport()))
    index = workspace / "prepared"
    metadata = build_index(corpus, workspace, index, OfflineEmbedder(), progress=lambda *args, **kwargs: None)
    target = next(symbol for symbol in metadata["catalog"]["repositories"]["fixture"]["symbols"]
                  if symbol["symbol_name"] == "normalize_inputs")
    relevance = {key: target[key] for key in ("symbol_id", "symbol_name", "file_path", "start_line", "end_line")}
    relevance.update(grade=3, rationale="Original fixture returns the provided values.")
    queries = [QueryRecord(query_id=f"fixture-{number}", repo_id="fixture", query=query,
                           category="behavioral", split=split, relevant_symbols=[relevance])
               for number, (query, split) in enumerate((("normalize_inputs", "dev"), ("values", "test")), 1)]
    return corpus, workspace, index, queries, tmp_path


def test_complete_capture_index_replay_run_and_report_regeneration(benchmark):
    corpus, workspace, prepared, queries, root = benchmark
    replay_index = workspace / "replayed"
    original = json.loads((prepared / "benchmark-index.json").read_text())
    replayed = build_index(corpus, workspace, replay_index, OfflineEmbedder(), prepared=prepared,
                          progress=lambda *args, **kwargs: None)
    assert original["catalog"]["corpus_fingerprint"] == replayed["catalog"]["corpus_fingerprint"]
    assert replayed["capture_method"] == "completed_capture_replay"
    assert replayed["repositories"]["fixture"]["embedded_documents"] > 0
    report = root / "run"
    result = execute_run(corpus, workspace, replay_index, queries, OfflineEmbedder(), report,
                         repeats=1, include_drafts=True)
    assert result["label_status"] == "PROVISIONAL_DRAFT_LABELS"
    assert result["review_counts"] == {"draft": 2}
    assert all(value["queries"] == 2 for value in result["summary"].values())
    assert all(value["recall_at_5"] == 1 for value in result["summary"].values())
    regenerated = root / "regenerated"
    assert evaluate(report, queries, regenerated, include_drafts=True) == result
    assert (regenerated / "comparison.md").read_bytes() == (report / "evaluation/comparison.md").read_bytes()
    with pytest.raises(ValueError, match="Human review is pending"):
        evaluate(report, queries, root / "unreviewed")
    # Synthetic test-only reviewer records exercise the gate, not live human judgments.
    approved = [query.model_copy(update={"review": Review(status="approved", reviewer="fixture-reviewer",
                                                           reviewed_at="2026-11-29")}) for query in queries]
    final = evaluate(report, approved, root / "reviewed")
    assert final["label_status"] == "HUMAN_REVIEWED" and final["review_counts"] == {"approved": 2}


def test_drafts_are_rejected_before_inference_or_output_creation(benchmark):
    corpus, workspace, index, queries, root = benchmark

    class NoQueries(OfflineEmbedder):
        def embed_query(self, text):
            raise AssertionError("Draft gate must precede inference")

    with pytest.raises(ValueError, match="Human review is pending"):
        execute_run(corpus, workspace, index, queries, NoQueries(), root / "not-created")
    assert not (root / "not-created").exists()


def test_source_audit_checks_ranges_and_keeps_draft_status(benchmark):
    corpus, workspace, prepared, queries, root = benchmark
    result = audit(corpus, workspace, prepared, queries, root / "audit")
    assert result["review_counts"] == {"draft": 2}
    assert result["queries"] == result["judgments"] == 2
    assert result["verified_chunks"] >= 1
    assert result["findings"] == [{
        "query_id": queries[1].query_id,
        "same_file_name_collisions": [],
        "dev_target_overlap": [queries[0].relevant_symbols[0].symbol_id],
    }]

    target = queries[0].relevant_symbols[0]
    stale_target = target.model_copy(update={"end_line": target.end_line + 1})
    stale_query = queries[0].model_copy(update={"relevant_symbols": [stale_target]})
    with pytest.raises(ValueError, match="stale relevance evidence"):
        audit(corpus, workspace, prepared, [stale_query], root / "stale")
    assert not (root / "stale").exists()


def test_evaluator_rejects_tampering_source_mismatch_and_changed_queries(benchmark):
    corpus, workspace, index, queries, root = benchmark
    output = root / "run"
    execute_run(corpus, workspace, index, queries, OfflineEmbedder(), output, repeats=1, include_drafts=True)
    changed = [queries[0].model_copy(update={"query": "different query"}), queries[1]]
    with pytest.raises(ValueError, match="queries/splits"):
        evaluate(output, changed, root / "changed-query", include_drafts=True)
    predictions = output / "predictions.jsonl"
    predictions.write_text(predictions.read_text() + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="digest mismatch"):
        evaluate(output, queries, root / "bad-digest", include_drafts=True)
    rows = [json.loads(line) for line in predictions.read_text().splitlines() if line]
    rows[0]["results"][0]["start_line"] += 1
    predictions.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    run = json.loads((output / "run.json").read_text())
    run["predictions_sha256"] = file_digest(predictions)
    write_json(output / "run.json", run)
    with pytest.raises(ValueError, match="captured chunk catalog"):
        evaluate(output, queries, root / "bad-source", include_drafts=True)


def test_failed_query_run_never_becomes_an_evaluable_completed_artifact(benchmark):
    corpus, workspace, index, queries, root = benchmark

    class Failure(OfflineEmbedder):
        def embed_query(self, text):
            raise RuntimeError("original controlled failure")

    output = root / "failed"
    with pytest.raises(RuntimeError, match="controlled failure"):
        execute_run(corpus, workspace, index, queries, Failure(), output, repeats=1, include_drafts=True)
    assert json.loads((output / "run.json").read_text())["status"] == "failed"
    with pytest.raises(ValueError, match="completed run"):
        evaluate(output, queries, root / "cannot-evaluate", include_drafts=True)


def test_authored_dataset_has_requested_scope_and_valid_review_states():
    root = Path(__file__).resolve().parents[2]
    queries = load_queries(root / "experiments/dataset.jsonl")
    assert len(queries) == 60 and len({query.repo_id for query in queries}) == 3
    assert all(query.review.status == "draft" or query.review.reviewer for query in queries)
    assert sum(query.split == "dev" for query in queries) == 18
    assert sum(query.split == "test" for query in queries) == 42


def test_seed_resolution_never_invents_human_approval(benchmark):
    from app.benchmark.drafts import resolve_drafts

    _, _, index, queries, _ = benchmark
    target = queries[0].relevant_symbols[0]
    catalog = json.loads((index / "benchmark-index.json").read_text())["catalog"]
    definitions = {"fixture": {"paths": {"main": target.file_path}, "queries": [
        ["behavioral", "Find the original function", [["main", target.symbol_name, 3, "Original source evidence."]]],
    ]}}
    [draft] = resolve_drafts(definitions, catalog)
    assert draft.review.status == "draft" and draft.review.reviewer is None


def test_evaluate_cli_needs_saved_predictions_and_labels_without_source_or_model(benchmark, monkeypatch):
    from app.benchmark.__main__ import main

    corpus, workspace, index, queries, root = benchmark
    output = root / "run"
    execute_run(corpus, workspace, index, queries, OfflineEmbedder(), output, repeats=1, include_drafts=True)
    regenerated = root / "standalone-report"
    monkeypatch.setattr("sys.argv", ["benchmark", "evaluate", "--corpus", str(root / "missing.json"),
                                    "--dataset", str(output / "dataset.jsonl"), "--run-dir", str(output),
                                    "--output", str(regenerated), "--include-drafts"])
    main()
    assert (regenerated / "comparison.md").read_bytes() == (output / "evaluation/comparison.md").read_bytes()
