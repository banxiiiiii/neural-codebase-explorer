"""Supervised pair scoring over normalized syntax and saved symbol embeddings."""

import math

from app.exploration.structure import Facts, Structure, cosine, source


def dice(a, b):
    return 2 * len(a & b) / (len(a) + len(b)) if a or b else 1.0


def shingles(item):
    nodes = item.shape
    return set(zip(nodes, nodes[1:], nodes[2:]))


def operations(item):
    if item.reductions:
        return (item.operations - {"+=", "literal:0"}) | {"sum"}
    return item.operations


def features(a: Facts, b: Facts, seed_shape=None):
    left, right = operations(a), operations(b)
    syntax = dice(shingles(a) if seed_shape is None else seed_shape, shingles(b))
    return (
        syntax,
        dice(left, right) if left or right else syntax,
        float(left == right and (bool(left) or syntax == 1)),
        float(a.parameters == b.parameters),
        float(a.branches - a.reductions == b.branches - b.reductions),
        cosine(a, b),
    )


def eligible(item):
    return item.callable and len(item.shape) >= 4


def candidates(data: Structure, symbol_id: str, limit: int):
    seed = data.facts[symbol_id]
    if not eligible(seed):
        return []
    rows = []
    seed_shape = shingles(seed)
    for key, item in data.facts.items():
        if key == symbol_id or not eligible(item):
            continue
        values = features(seed, item, seed_shape)
        score = probability(values)
        if score >= 0.65:
            rows.append(
                dict(
                    source=source(item),
                    score=score,
                    syntax=values[0],
                    operations=values[1],
                    cosine=values[-1],
                )
            )
    return sorted(rows, key=lambda row: -row["score"])[:limit]


def probability(values):
    from app.exploration.clone_weights import BIAS, WEIGHTS

    logit = BIAS + sum(w * x for w, x in zip(WEIGHTS, values, strict=True))
    return 1 / (1 + math.exp(-logit))
