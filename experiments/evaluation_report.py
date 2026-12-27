"""Build a portable aggregate report from the recorded benchmark and intent examples."""

import json
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from app.benchmark.artifacts import load_queries
from app.benchmark.evaluation import evaluate
from app.ml.intent import classify

ROOT = Path(__file__).resolve().parent
TARGET = ROOT.parent / "backend/app/ml/evaluation.json"


def classification(groups):
    labels = [*groups, "uncertain"]
    matrix = [[0] * len(labels) for _ in groups]
    for row, queries in enumerate(groups.values()):
        for query in queries:
            matrix[row][labels.index(classify(query).label)] += 1
    metrics = []
    for i, row in enumerate(matrix):
        correct = row[i]
        predicted = sum(r[i] for r in matrix)
        metrics.append(
            dict(
                precision=correct / max(1, predicted),
                recall=correct / len(groups[labels[i]]),
                f1=2 * correct / (predicted + sum(row)),
            )
        )
    count = sum(map(sum, matrix))
    return dict(
        labels=labels,
        matrix=matrix,
        metrics=metrics,
        count=count,
        accuracy=sum(row[i] for i, row in enumerate(matrix)) / count,
        coverage=1 - sum(row[-1] for row in matrix) / count,
        macro_f1=mean(row["f1"] for row in metrics),
    )


def build():
    with TemporaryDirectory() as temp:
        bench = evaluate(
            ROOT / "results/provisional-jina",
            load_queries(ROOT / "dataset.jsonl"),
            Path(temp) / "evaluation",
            include_drafts=True,
        )
    if bench["label_status"] != "PROVISIONAL_DRAFT_LABELS":
        raise ValueError("Review benchmark provenance before updating the report")
    return dict(
        status=bench["label_status"],
        run=bench["run_fingerprint"],
        encoder=bench["encoder_kind"],
        retrieval={"all": bench["summary"], **bench["groups"]["split"]},
        intent=classification(
            json.loads((ROOT / "intent/holdout.json").read_text(encoding="utf8"))
        ),
    )


if __name__ == "__main__":
    TARGET.write_text(json.dumps(build(), indent=2) + "\n", encoding="utf8", newline="\n")
