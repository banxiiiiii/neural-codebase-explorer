"""On-demand projection with a bounded process-local cache."""

import math
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import perf_counter

from app.exploration.symbols import symbols


def project(vectors):
    import numpy as np
    from sklearn.cluster import HDBSCAN
    from umap import UMAP

    data = np.asarray(vectors, dtype=np.float32)
    coords = UMAP(
        n_neighbors=min(15, len(data) - 1),
        metric="cosine",
        n_jobs=1,
        random_state=42,
        init="random",
    ).fit_transform(data)
    labels = HDBSCAN(min_cluster_size=4, min_samples=3).fit_predict(data)
    if not np.isfinite(coords).all():
        raise ValueError("Projection failed")
    return [(float(x), float(y), int(label)) for (x, y), label in zip(coords, labels, strict=True)]


def build_map(snapshot, projector=project):
    start = perf_counter()
    items = symbols(snapshot.dense)
    valid = [i for i, s in enumerate(items) if any(s.vector)]
    vectors = [items[i].vector for i in valid]
    coords = {}
    method = "Small or repeated sample · index layout"
    if len(set(vectors)) >= 8:
        try:
            coords = dict(zip(valid, projector(vectors), strict=True))
            method = "UMAP · HDBSCAN"
        except Exception:
            method = "Projection unavailable · index layout"
    points = []
    for i, item in enumerate(items):
        angle = math.tau * i / len(items)
        x, y, cluster = coords.get(i, (math.cos(angle), math.sin(angle), -1))
        chunk = item.first
        points.append(
            dict(
                symbol_id=chunk.symbol_id,
                symbol_name=chunk.symbol_name,
                file_path=chunk.file_path,
                chunk_id=chunk.chunk_id,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                x=x,
                y=y,
                cluster=cluster,
                projected=i in coords,
            )
        )
    return dict(
        state="ready",
        method=method,
        points=points,
        encoder=snapshot.embedding.model_id,
        build_ms=(perf_counter() - start) * 1000,
    )


class MapCache:
    def __init__(self, projector=project):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="map")
        self.jobs = OrderedDict()
        self.lock = Lock()
        self.projector = projector

    def get(self, repo, snapshot, retry=False):
        # Projection settings are immutable during a process. A version includes the encoder.
        key = repo, snapshot.version
        with self.lock:
            job = self.jobs.get(key)
            if job and job.done() and retry:
                del self.jobs[key]
                job = None
            if not job:
                while len(self.jobs) >= 4:
                    expired = next((k for k, f in self.jobs.items() if f.done()), None)
                    if expired is None:
                        return {"state": "busy"}
                    del self.jobs[expired]
                job = self.pool.submit(build_map, snapshot, self.projector)
                self.jobs[key] = job
            self.jobs.move_to_end(key)
            if not job.done():
                return {"state": "pending"}
            return {"state": "failed"} if job.exception() else job.result()

    def close(self):
        self.pool.shutdown(cancel_futures=True)
