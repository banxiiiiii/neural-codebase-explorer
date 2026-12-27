"""Deterministic isolation forest over per-callable source metrics."""

import math
import random
from statistics import median, pstdev

from app.exploration.structure import Structure, source

METRICS = ("lines", "parameters", "branches", "nesting depth", "calls")
MINIMUM = 8


def correction(n):
    return 2 * sum(1 / i for i in range(2, n + 1))


def isolation_scores(rows, trees=64):
    # Grow each tree on a subsample and score all observations during traversal.
    size = min(len(rows), 128)
    if size < 2:
        return [0.5] * len(rows)
    rng = random.Random(23)
    depths = [0.0] * len(rows)
    height = math.ceil(math.log2(size))

    def split(sample, targets, depth):
        if not targets:
            return
        if len(sample) > 1 and depth < height:
            columns = list(range(len(rows[0])))
            rng.shuffle(columns)
            for col in columns:
                values = [rows[i][col] for i in sample]
                low, high = min(values), max(values)
                if low == high:
                    continue
                cut = low + rng.random() * (high - low)

                def divide(indices):
                    left, right = [], []
                    for i in indices:
                        (left if rows[i][col] <= cut else right).append(i)
                    return left, right

                for branch, group in zip(divide(sample), divide(targets), strict=True):
                    split(branch, group, depth + 1)
                return
        path = depth + correction(len(sample))
        for i in targets:
            depths[i] += path

    indices = list(range(len(rows)))
    for _ in range(trees):
        split(rng.sample(indices, size), indices, 0)
    return [2 ** (-path / (trees * correction(size))) for path in depths]


def outliers(data: Structure, limit: int):
    items = [item for item in data.facts.values() if item.callable]
    rows = [item.metrics for item in items]
    if len(rows) < MINIMUM or len(set(rows)) == 1:
        return len(rows), []
    stats = [(median(col), pstdev(col)) for col in zip(*rows, strict=True)]
    ranked = []
    for item, values, score in zip(items, rows, isolation_scores(rows), strict=True):
        if score < 0.55:
            continue
        differences = [
            (abs(value - middle) / spread, name, value, middle)
            for name, value, (middle, spread) in zip(METRICS, values, stats, strict=True)
            if spread and value != middle
        ]
        if differences:
            ranked.append(
                dict(
                    source=source(item),
                    score=score,
                    differences=[
                        dict(metric=name, value=value, median=middle)
                        for _, name, value, middle in sorted(differences, reverse=True)[:2]
                    ],
                )
            )
    return len(rows), sorted(ranked, key=lambda row: -row["score"])[:limit]
