"""Temporary result ownership and reversible relevance feedback."""

import math
import secrets
from dataclasses import dataclass, field
from hashlib import sha256
from time import monotonic

from app.learning.trainer import dot
from app.schemas.insights import Confidence


@dataclass
class Session:
    key: str
    version: str
    query_id: str
    features: dict
    vectors: dict
    query: list
    order: list
    profile: int | None
    weights: list | None = None
    confidence: Confidence | None = None
    token: str = field(default_factory=lambda: secrets.token_hex(16))
    votes: dict = field(default_factory=dict)
    expires: float = field(default_factory=lambda: monotonic() + 1800)

    def refine(self):
        if not self.votes or not any(self.query):
            return self.order
        length = math.hypot(*self.query)
        direction = [v / length for v in self.query]
        for label, alpha in ((1, 0.75), (-1, -0.35)):
            ids = [i for i, v in self.votes.items() if v == label]
            for identity in ids:
                for j, value in enumerate(self.vectors[identity]):
                    direction[j] += alpha * value / len(ids)
        similarity = sorted(self.order, key=lambda s: -dot(self.vectors[s], direction))
        ranks = {s: i for i, s in enumerate(similarity)}
        old = {s: i for i, s in enumerate(self.order)}
        # Keep direct preferences first, blend centroid and baseline ranks within each band.
        return sorted(self.order, key=lambda s: (-self.votes.get(s, 0), ranks[s] + 0.5 * old[s]))


def query_digest(query):
    return sha256(" ".join(query.casefold().split()).encode()).hexdigest()


def create_session(key, snapshot, request, comparison, profile, weights):
    neural = request.rerank and "neural" in comparison.columns
    pool = comparison.columns["neural" if neural else "hybrid"]
    ranks = {
        name: {chunk.chunk_id: 1 / i for i, (_, chunk) in enumerate(rows, 1)}
        for name, rows in comparison.raw.items()
    }
    by_chunk = {
        c.chunk_id: v for c, v in zip(snapshot.dense.chunks, snapshot.dense.vectors, strict=True)
    }
    hybrid = {r.chunk_id: r.score for r in comparison.columns["hybrid"]}
    features, vectors = {}, {}
    normalized = " ".join(request.query.casefold().split())
    for i, hit in enumerate(pool, 1):
        cid = hit.chunk_id
        name = hit.symbol_name.split(".")[-1].casefold()
        features[hit.symbol_id] = [
            ranks["lexical"].get(cid, 0),
            ranks["dense"].get(cid, 0),
            hybrid.get(cid, 0),
            float(name in normalized),
            hit.score if neural else 0.0,
            float(neural),
            float(cid in hybrid),
            1 / i,
        ]
        vectors[hit.symbol_id] = by_chunk[cid]
    if weights:
        pool = sorted(pool, key=lambda hit: -dot(weights, features[hit.symbol_id]))
    session = Session(
        key,
        snapshot.version,
        query_digest(request.query),
        features,
        vectors,
        comparison.vector,
        [h.symbol_id for h in pool],
        profile,
        weights=weights,
    )
    return session, pool
