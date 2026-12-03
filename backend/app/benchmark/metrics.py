"""Symbol-level metrics; unjudged symbols have zero relevance."""

import math
from statistics import mean, median


def query_metrics(ranked_symbols: list[str], grades: dict[str, int]) -> dict[str, float]:
    if not grades or any(type(grade) is not int or not 1 <= grade <= 3 for grade in grades.values()):
        raise ValueError("Metrics require positive integer relevance grades between 1 and 3")
    if len(ranked_symbols) != len(set(ranked_symbols)):
        raise ValueError("Duplicate displayed symbols would inflate evaluation metrics")
    recall = sum(symbol in grades for symbol in ranked_symbols[:5]) / len(grades)
    reciprocal = next((1 / rank for rank, symbol in enumerate(ranked_symbols[:10], 1)
                       if symbol in grades), 0.0)

    def dcg(values):
        return sum((2 ** grade - 1) / math.log2(rank + 1) for rank, grade in enumerate(values, 1))

    ideal = dcg(sorted(grades.values(), reverse=True)[:10])
    return {"recall_at_5": recall, "mrr_at_10": reciprocal,
            "ndcg_at_10": dcg([grades.get(symbol, 0) for symbol in ranked_symbols[:10]]) / ideal}


def summarize(rows: list[dict]) -> dict:
    if not rows:
        raise ValueError("Cannot summarize an empty evaluation set")
    timings = sorted(value for row in rows for value in row["latency_ms"])
    if not timings or any(not math.isfinite(value) or value < 0 for value in timings):
        raise ValueError("Latency measurements must be finite nonnegative values")
    return {"queries": len(rows), **{key: mean(row[key] for row in rows)
                                    for key in ("recall_at_5", "mrr_at_10", "ndcg_at_10")},
            "latency_p50_ms": median(timings),
            "latency_p95_ms": timings[math.ceil(0.95 * len(timings)) - 1]}
