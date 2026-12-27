"""Read-only analysis over a single active, explicitly versioned snapshot."""

from threading import Lock

from fastapi import HTTPException

from app.exploration.anomalies import MINIMUM, outliers
from app.exploration.clones import candidates, eligible
from app.exploration.graph import related
from app.exploration.impact import predict
from app.exploration.structure import analyze
from app.ml.graph_sage import train_graph
from app.schemas.analysis import (
    AnomalyRequest,
    AnomalyResponse,
    CloneResponse,
    GraphResponse,
    ImpactRequest,
    ImpactResponse,
    LearnedGraphResponse,
)
from app.schemas.search import SimilarRequest


def register(app, active):
    lock = Lock()
    previous = analysis = None
    graph_lock = Lock()
    graph_data = model = None

    def structure(body):
        nonlocal previous, analysis
        snapshot = active(body.repo_id, body.index_version)
        with lock:
            if previous is not snapshot:
                analysis = analyze(snapshot)
                previous = snapshot
            return analysis

    @app.post("/api/graph", response_model=GraphResponse)
    def graph(body: SimilarRequest):
        data = structure(body)
        if body.symbol_id not in data.facts:
            raise HTTPException(404, "Unknown symbol in this index.")
        return dict(
            repo_id=body.repo_id,
            index_version=body.index_version,
            results=related(data, body.symbol_id, body.top_k),
        )

    @app.post("/api/graph/learned", response_model=LearnedGraphResponse)
    def learned_graph(body: SimilarRequest):
        nonlocal graph_data, model
        data = structure(body)
        if body.symbol_id not in data.facts:
            raise HTTPException(404, "Unknown symbol in this index.")
        with graph_lock:
            if graph_data is not data:
                model = train_graph(data)
                graph_data = data
            trained = model
        return dict(
            repo_id=body.repo_id,
            index_version=body.index_version,
            metrics=trained.metrics,
            results=trained.neighbors(data, body.symbol_id, body.top_k),
        )

    @app.post("/api/impact", response_model=ImpactResponse)
    def impact(body: ImpactRequest):
        data = structure(body)
        if body.symbol_id not in data.facts:
            raise HTTPException(404, "Unknown symbol in this index.")
        count, rows = predict(data, body.symbol_id, body.change, body.top_k)
        return dict(
            repo_id=body.repo_id, index_version=body.index_version, count=count, results=rows
        )

    @app.post("/api/clones", response_model=CloneResponse)
    def clones(body: SimilarRequest):
        data = structure(body)
        if body.symbol_id not in data.facts:
            raise HTTPException(404, "Unknown symbol in this index.")
        return dict(
            repo_id=body.repo_id,
            index_version=body.index_version,
            eligible=eligible(data.facts[body.symbol_id]),
            results=candidates(data, body.symbol_id, body.top_k),
        )

    @app.post("/api/anomalies", response_model=AnomalyResponse)
    def anomalies(body: AnomalyRequest):
        count, rows = outliers(structure(body), body.top_k)
        return dict(
            repo_id=body.repo_id,
            index_version=body.index_version,
            count=count,
            minimum=MINIMUM,
            results=rows,
        )
