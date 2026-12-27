"""Estimate the chance of a useful vote from original reciprocal rank."""

import math
from collections import defaultdict
from statistics import mean

from app.schemas.insights import Confidence


def estimate(groups, features):
    """Fit a sigmoid on complete impressions, with disjoint query validation."""
    train, validation = [], []
    for ordinal, group in groups:
        if ordinal is not None:
            (validation if ordinal % 5 == 0 else train).append(group)
    report = Confidence(
        state="collecting", groups=len(groups), train=len(train), validation=len(validation)
    )
    if len(train) < 24 or len(validation) < 6:
        return report
    # Give each question equal weight. Aggregate repeated ranks before optimization.
    totals = defaultdict(float)
    for group in train:
        for x, y in group:
            totals[x, y] += 1 / (len(train) * len(group))
    prior = sum(w * y for (_, y), w in totals.items())
    bias = math.log(prior / (1 - prior))
    slope = 0.0

    def predict(x):
        return 1 / (1 + math.exp(-max(-40, min(40, bias + slope * x))))

    for _ in range(100):
        db, ds = 0.0, -0.01 * slope
        for (x, y), w in totals.items():
            error = (y - predict(x)) * w
            db += error
            ds += error * x
        bias += db
        slope += ds

    def loss(fn):
        return mean(mean((fn(x) - y) ** 2 for x, y in group) for group in validation)

    report.baseline = loss(lambda _: prior)
    report.brier = loss(predict)
    report.state = "inconclusive"
    if report.brier + 1e-6 < report.baseline:
        report.state = "ready"
        report.estimates = {symbol: predict(values[-1]) for symbol, values in features.items()}
    return report
