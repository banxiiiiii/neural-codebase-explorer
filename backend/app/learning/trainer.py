"""Small pairwise logistic ranker. Only explicit judgments form training pairs."""

import math
from itertools import product
from statistics import mean
from time import perf_counter

FEATURES = 8
MIN_GROUPS = 30
RETRAIN_AFTER = 10


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def valid(weights):
    return (
        isinstance(weights, list)
        and len(weights) == FEATURES
        and all(type(x) in (int, float) and -100 <= x <= 100 for x in weights)
    )


def split(groups):
    # Append-only first-seen group order keeps earlier validation queries out of training.
    train, test = [], []
    for ordinal, group in groups:
        (test if ordinal % 5 == 0 else train).append(group)
    return train, test


def fit(groups):
    samples = []
    for group in groups:
        positive = [x for x, label in group if label == 1]
        negative = [x for x, label in group if label == -1]
        if not positive or not negative:
            raise ValueError("Both labels required")
        for good, bad in product(positive, negative):
            difference = [a - b for a, b in zip(good, bad, strict=True)]
            # The two opposite orientations have identical gradients without an intercept.
            samples.append((difference, 1 / (len(positive) * len(negative) * len(groups))))
    weights = [0.0] * FEATURES
    for _ in range(100):
        grad = [-0.02 * w for w in weights]
        for values, ratio in samples:
            factor = ratio / (1 + math.exp(min(50, dot(weights, values))))
            for i, value in enumerate(values):
                grad[i] += value * factor
        weights = [w + g for w, g in zip(weights, grad, strict=True)]
    if not valid(weights):
        raise ValueError("Invalid weights")
    return weights


def evaluate(groups, weights, clock=perf_counter):
    dcg, agreement = [], []
    start = clock()
    for group in groups:
        # Use baseline order for ties. Last feature is reciprocal original rank.
        ranked = sorted(
            ((dot(x, weights) if weights else x[-1], x[-1], y) for x, y in group),
            key=lambda item: item[:2],
            reverse=True,
        )
        positive = [i for i, row in enumerate(ranked) if row[-1] == 1]
        negative = [i for i, row in enumerate(ranked) if row[-1] == -1]
        agreement.append(mean(a < b for a, b in product(positive, negative)))
        ideal = sum(1 / math.log2(i + 2) for i in range(min(10, len(positive))))
        dcg.append(sum(1 / math.log2(i + 2) for i in positive if i < 10) / ideal)
    return dict(
        ndcg=mean(dcg),
        agreement=mean(agreement),
        ms=(clock() - start) * 1000 / len(groups),
        per_query=dcg,
    )


def train(groups, current=None):
    training, validation = split(groups)
    if len(training) < 24 or len(validation) < 6:
        raise ValueError("Insufficient split")
    weights = fit(training)
    before = evaluate(validation, current)
    after = evaluate(validation, weights)
    eligible = after["ndcg"] > before["ndcg"] and after["agreement"] >= before["agreement"]
    return weights, dict(
        train=len(training),
        validation=len(validation),
        current=before,
        candidate=after,
        eligible=eligible,
    )
