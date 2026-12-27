"""Bounded reverse dependency traversal and experimental review prioritization."""

from collections import deque
from functools import lru_cache

import numpy as np

from app.exploration.graph import adjacency
from app.exploration.structure import Structure, cosine, source

REVERSE = ("called by", "called via import by", "base of", "referenced by", "imported by")

# Pilot judgments for review priority, not observed breakage. Each pair is
# (low priority example, high priority example) for the indicated change.
# Examples contain distance, terminal dependency kind, and embedding cosine.
SCENARIOS = {
    "signature": [
        ((3, "imported by", 0.2), (1, "called by", 0.1)),
        ((3, "called by", 0.1), (1, "called via import by", 0.4)),
        ((2, "imported by", 0.3), (1, "base of", 0.2)),
        ((3, "referenced by", 0.6), (1, "referenced by", 0.4)),
        ((2, "referenced by", 0.2), (2, "called by", 0.7)),
        ((3, "base of", 0.1), (1, "imported by", 0.8)),
        ((1, "imported by", 0.1), (2, "base of", 0.8)),
    ],
    "behavior": [
        ((2, "imported by", 0.8), (1, "called by", 0.2)),
        ((1, "imported by", 0.4), (2, "called via import by", 0.7)),
        ((3, "referenced by", 0.3), (1, "referenced by", 0.8)),
        ((2, "base of", 0.1), (1, "base of", 0.6)),
        ((3, "called by", 0.1), (2, "called by", 0.6)),
        ((2, "referenced by", 0.2), (3, "called by", 0.9)),
        ((1, "base of", 0.05), (1, "called by", 0.6)),
    ],
}


def features(change, hops, relation, similarity):
    return [
        1,
        1 / hops,
        float(relation.startswith("called")),
        float(relation == "base of"),
        float(relation == "imported by"),
        similarity,
        float(change == "signature"),
        float(change == "signature" and relation in {"base of", "imported by"}),
    ]


@lru_cache(maxsize=1)
def weights():
    examples = [
        (features(change, *point), label)
        for change, pairs in SCENARIOS.items()
        for pair in pairs
        for label, point in enumerate(pair)
    ]
    x, y = map(np.array, zip(*examples, strict=True))
    w = np.zeros(x.shape[1])
    for _ in range(200):
        w += x.T @ (y - 1 / (1 + np.exp(-(x @ w)))) / len(y) - 0.015 * w
    return w


def predict(data: Structure, seed: str, change: str, limit: int):
    graph = adjacency(data)
    queue = deque([(seed, [])])
    seen = {seed}
    rows = []
    while queue:
        key, path = queue.popleft()
        if len(path) >= 3:
            continue
        for target in sorted(graph[key]):
            if target in seen:
                continue
            relation = next((r for r in REVERSE if r in graph[key][target]), None)
            if not relation:
                continue
            seen.add(target)
            item = data.facts[target]
            steps = [*path, dict(relation=relation, source=source(item))]
            similarity = cosine(data.facts[seed], item)
            x = features(change, len(steps), relation, similarity)
            score = float(1 / (1 + np.exp(-np.dot(weights(), x))))
            rows.append(dict(path=steps, score=score))
            queue.append((target, steps))
    return len(rows), sorted(rows, key=lambda row: -row["score"])[:limit]
