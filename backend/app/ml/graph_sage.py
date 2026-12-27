"""One-layer mean GraphSAGE on an immutable snapshot, trained by link prediction."""

from dataclasses import dataclass
from random import Random

import numpy as np

from app.exploration.graph import adjacency
from app.exploration.structure import Structure, source

MIN_PAIRS = 5
MAX_PAIRS = 1024


def normalize(rows):
    return rows / np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1e-10)


def aggregate(features, edges):
    """Concatenate a node's own features with the mean of adjacent features."""
    sums = np.zeros_like(features)
    degree = np.zeros((len(features), 1))
    for a, b in edges:
        sums[a] += features[b]
        sums[b] += features[a]
        degree[a] += 1
        degree[b] += 1
    return np.concatenate((features, sums / np.maximum(1, degree)), axis=1)


def examples(keys, graph):
    """Bound positive sampling and never draw a known edge as a negative."""
    rng = Random(28)
    indices = {key: i for i, key in enumerate(keys)}
    edges = sorted(
        (i, indices[other])
        for i, key in enumerate(keys)
        for other in graph.get(key, ())
        if i < indices[other]
    )
    selected = rng.sample(edges, min(len(edges), MAX_PAIRS))
    nodes = sorted({v for edge in edges for v in edge})
    negatives = set()
    if len(nodes) >= 3:
        for _ in range(20 * len(selected)):
            a, b = sorted(rng.sample(nodes, 2))
            if keys[b] not in graph[keys[a]]:
                negatives.add((a, b))
                if len(negatives) == len(selected):
                    break
    negatives = sorted(negatives)
    rng.shuffle(negatives)
    return edges, selected[: len(negatives)], negatives


def fit(inputs, positive, negative):
    """Optimize dot-product link logits with binary cross-entropy and L2 decay."""
    left, right = np.array(positive + negative).T
    targets = np.repeat([1.0, 0.0], len(positive))
    rng = np.random.default_rng(28)
    weights = rng.normal(0, 0.12, (inputs.shape[1], 24))
    for _ in range(50):
        hidden = np.tanh(inputs @ weights)
        scores = (hidden[left] * hidden[right]).sum(axis=1)
        error = (1 / (1 + np.exp(-scores)) - targets)[:, None] / len(targets)
        grad = np.zeros_like(hidden)
        np.add.at(grad, left, error * hidden[right])
        np.add.at(grad, right, error * hidden[left])
        weights -= 1.5 * (inputs.T @ (grad * (1 - hidden**2)) + 0.002 * weights)
    return weights


def agreement(vectors, positive, negative):
    def scores(pairs):
        a, b = np.array(pairs).T
        return (vectors[a] * vectors[b]).sum(axis=1)

    delta = scores(positive) - scores(negative)
    return float(np.mean((delta > 0) + 0.5 * (delta == 0)))


@dataclass
class GraphModel:
    keys: list[str]
    graph: dict
    raw: np.ndarray
    learned: np.ndarray | None
    metrics: dict

    def neighbors(self, data, symbol, limit):
        if self.learned is None or not self.graph.get(symbol):
            return []
        i = self.keys.index(symbol)
        values = self.learned @ self.learned[i]
        baseline = self.raw @ self.raw[i]
        order = sorted(
            (j for j, k in enumerate(self.keys) if j != i and self.graph.get(k)),
            key=lambda j: (-values[j], self.keys[j]),
        )
        return [
            dict(
                source=source(data.facts[self.keys[j]]),
                cosine=float(np.clip(values[j], -1, 1)),
                baseline=float(np.clip(baseline[j], -1, 1)),
                relations=sorted(self.graph[symbol].get(self.keys[j], ())),
            )
            for j in order[:limit]
        ]


def train_graph(data: Structure):
    graph = adjacency(data)

    def position(key):
        chunk = data.facts[key].symbol.first
        return chunk.file_path, chunk.start_line, chunk.symbol_name

    keys = sorted(data.facts, key=position)
    edges, positive, negative = examples(keys, graph)
    metrics = dict(edges=len(edges), pairs=len(positive), validation=0)
    if len(positive) < MIN_PAIRS:
        return GraphModel(keys, graph, np.empty((0, 0)), None, metrics)
    raw = normalize(np.asarray([data.facts[k].symbol.vector for k in keys]))
    # Bound encoder width across offline and pretrained backends.
    rng = np.random.default_rng(28)
    compressed = normalize(raw @ rng.normal(size=(raw.shape[1], 48)))
    stats = normalize(np.log1p([data.facts[k].metrics for k in keys]))
    features = np.concatenate((compressed, 0.35 * stats), axis=1)
    count = max(1, len(positive) // 5)
    withheld = set(positive[:count])
    inputs = aggregate(features, [edge for edge in edges if edge not in withheld])
    weights = fit(inputs, positive[count:], negative[count:])
    validation = normalize(np.tanh(inputs @ weights))
    metrics.update(
        validation=count,
        baseline=agreement(raw, positive[:count], negative[:count]),
        learned=agreement(validation, positive[:count], negative[:count]),
    )
    # Restore observed links for navigation only after validation.
    learned = normalize(np.tanh(aggregate(features, edges) @ weights))
    return GraphModel(keys, graph, raw, learned, metrics)
