"""Fit a temporary low-rank query projection without modifying the frozen encoder."""

from statistics import mean

import numpy as np

from app.learning.trainer import split

MIN_TRAIN = 8
MIN_VALIDATION = 2
RANK = 8


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-10)


def project(x, weights):
    down, up = weights
    return unit(x + (x @ down) @ up)


def fit(training):
    """Pairwise logistic loss on the gap between positive and negative centroids."""
    x = unit(np.asarray([q for q, _, _ in training], dtype=float))
    differences = np.asarray([np.mean(g, axis=0) - np.mean(b, axis=0) for _, g, b in training])
    width = x.shape[1]
    rank = min(RANK, width)
    down = np.random.default_rng(31).normal(0, 1 / np.sqrt(width), (width, rank))
    up = np.zeros((rank, width))
    for _ in range(60):
        hidden = x @ down
        raw = x + hidden @ up
        adapted = unit(raw)
        gap = np.sum(adapted * differences, axis=1, keepdims=True)
        gradient = -8 * differences / (1 + np.exp(8 * gap)) / len(training)
        gradient = (
            gradient - adapted * (gradient * adapted).sum(axis=1, keepdims=True)
        ) / np.maximum(np.linalg.norm(raw, axis=1, keepdims=True), 1e-10)
        gd = x.T @ (gradient @ up.T)
        gu = hidden.T @ gradient
        down -= 0.35 * (gd + 0.002 * down)
        up -= 0.35 * (gu + 0.002 * up)
    return down, up


def agreement(groups, weights=None):
    rates = []
    for query, good, bad in groups:
        q = unit(np.asarray(query, dtype=float))
        if weights is not None:
            q = project(q, weights)
        gaps = (np.asarray(good) @ q)[:, None] - (np.asarray(bad) @ q)[None, :]
        rates.append(float(np.mean((gaps > 0) + 0.5 * (gaps == 0))))
    return mean(rates)


def trial(snapshot, request, vector, examples, simulated):
    training, validation = split(examples)
    baseline = snapshot.dense.search(vector, request.top_k)
    result = dict(
        repo_id=request.repo_id,
        index_version=snapshot.version,
        baseline=baseline,
        results=[],
        training=len(training),
        validation=len(validation),
        rank=min(RANK, snapshot.dense.dimension),
        simulated=simulated,
        state="collecting",
    )
    if len(training) < MIN_TRAIN or len(validation) < MIN_VALIDATION:
        return result
    weights = fit(training)
    before = agreement(validation)
    after = agreement(validation, weights)
    adapted = project(unit(np.asarray(vector, dtype=float)), weights)
    result.update(
        before=before,
        after=after,
        state="improved" if after > before else "inconclusive",
        results=snapshot.dense.search(adapted.tolist(), request.top_k),
    )
    return result
