import json
import sqlite3
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import sha256
from threading import RLock
from time import monotonic

from app.learning.active import suggest
from app.learning.confidence import estimate
from app.learning.feedback import create_session, query_digest
from app.learning.store import LearningStore
from app.learning.trainer import MIN_GROUPS, RETRAIN_AFTER, split, train
from app.retrieval.comparison import compare
from app.retrieval.service import IncompatibleIndex
from app.schemas.insights import Confidence


class Learning:
    def __init__(self, directory, service):
        self.store = LearningStore(directory / "learning.sqlite3")
        self.service = service
        self.closing = False
        self.sessions = OrderedDict()
        self.lock = RLock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ranker")

    def key(self, repo, snapshot):
        config = [
            repo,
            "pair-v1",
            asdict(snapshot.embedding),
            snapshot.chunking_version,
            asdict(self.service.hybrid),
            getattr(self.service.reranker, "revision", None),
        ]
        return sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()

    def search(self, request, snapshot):
        if snapshot.embedding != self.service.worker.embedder.config:
            raise IncompatibleIndex
        key = self.key(request.repo_id, snapshot)
        with self.lock:
            profile, weights = self.store.profile(key) if request.adaptive else (None, None)
        result = compare(self.service, request, snapshot, neural=request.rerank)
        if "hybrid" not in result.columns:
            raise RuntimeError("Embedding failed")
        session, pool = create_session(key, snapshot, request, result, profile, weights)
        if session.features and (request.feedback or request.adaptive):
            try:
                with self.lock:
                    groups = self.store.calibration_groups(session)
                session.confidence = estimate(groups, session.features)
            except (ValueError, sqlite3.Error, ArithmeticError):
                session.confidence = Confidence(state="unavailable")
        with self.lock:
            self.sessions[session.token] = session
            while len(self.sessions) > 96:
                self.sessions.popitem(last=False)
        return pool, session, result

    def vote(self, key, version, token, symbol, label):
        with self.lock:
            s = self.sessions.get(token)
            if (
                not s
                or monotonic() >= s.expires
                or s.key != key
                or s.version != version
                or symbol not in s.features
            ):
                raise ValueError("Stale or unknown feedback session")
            if s.votes.get(symbol, 0) != label:
                self.store.vote(s, symbol, label)
                if label:
                    s.votes[symbol] = label
                else:
                    s.votes.pop(symbol, None)
                self._schedule(key)
            return dict(order=s.refine(), votes=s.votes.copy(), suggestion=suggest(s))

    def _schedule(self, key):
        latest = self.store.latest(key)
        if latest and latest[1] == "training":
            return
        needed = MIN_GROUPS
        if latest and latest[1] not in ("failed", "interrupted"):
            needed = max(needed, latest[0] + RETRAIN_AFTER)
        if self.store.count_groups(key) < needed:
            return
        groups = self.store.groups(key)
        rows = [(i, g) for i, _, g in groups]
        training, test = split(rows)
        if len(rows) < needed or len(test) < 6 or len(training) < 24:
            return
        parent, current = self.store.profile(key)
        identity = self.store.start(key, groups, parent)
        self.pool.submit(self._fit, key, identity, rows, current)

    def _fit(self, key, identity, rows, current):
        try:
            weights, metrics = train(rows, current)
            state = "ready" if metrics["eligible"] else "inconclusive"
        except Exception:
            state, weights, metrics = "failed", None, None
        with self.lock:
            self.store.finish(identity, state, weights, metrics)
            if state != "failed" and not self.closing:
                self._schedule(key)

    def status(self, key):
        with self.lock:
            return self.store.status(key)

    def adapter_examples(self, key, version, query):
        """Copy only live, fully judged impressions. Do not reload private vectors from disk."""
        excluded = query_digest(query)
        with self.lock:
            ordinals = self.store.split_ordinals(key)
            now = monotonic()
            rows = {}
            for s in self.sessions.values():
                if (
                    s.key != key
                    or s.version != version
                    or s.query_id == excluded
                    or now >= s.expires
                    or set(s.votes.values()) != {1, -1}
                    or not any(s.query)
                ):
                    continue
                good = [s.vectors[k] for k, v in s.votes.items() if v == 1 and any(s.vectors[k])]
                bad = [s.vectors[k] for k, v in s.votes.items() if v == -1 and any(s.vectors[k])]
                if good and bad:
                    rows[s.query_id] = (s.query, good, bad)
            return sorted((ordinals[q], rows[q]) for q in rows if q in ordinals)

    def change(self, key, expected, target, rollback=False):
        with self.lock:
            self.store.change(key, expected, target, rollback)
            return self.store.status(key)

    def close(self):
        with self.lock:
            self.closing = True
        self.pool.shutdown()
        self.store.db.close()
