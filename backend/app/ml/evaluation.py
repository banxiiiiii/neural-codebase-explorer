"""Serve the packaged evaluation without reading repositories or loading models."""

from pathlib import Path
from time import process_time
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, FiniteFloat

from app.ml.runtime import accelerator_memory


class Method(BaseModel):
    queries: int
    recall_at_5: FiniteFloat
    mrr_at_10: FiniteFloat
    ndcg_at_10: FiniteFloat
    latency_p50_ms: FiniteFloat
    latency_p95_ms: FiniteFloat


class Comparison(BaseModel):
    dense: Method
    lexical: Method
    hybrid: Method


class Splits(BaseModel):
    all: Comparison
    dev: Comparison
    test: Comparison


class ClassMetrics(BaseModel):
    precision: FiniteFloat
    recall: FiniteFloat
    f1: FiniteFloat


class Classification(BaseModel):
    labels: list[str]
    matrix: list[list[int]]
    metrics: list[ClassMetrics]
    count: int
    accuracy: FiniteFloat
    coverage: FiniteFloat
    macro_f1: FiniteFloat


class SavedReport(BaseModel):
    status: Literal["PROVISIONAL_DRAFT_LABELS"]
    run: str
    encoder: str
    retrieval: Splits
    intent: Classification


class Resources(BaseModel):
    cpu_seconds: FiniteFloat
    rss_mib: FiniteFloat | None
    cuda: dict[str, FiniteFloat] | None


class Report(SavedReport):
    runtime: Resources


def report() -> Report:
    try:
        saved = SavedReport.model_validate_json(
            Path(__file__).with_name("evaluation.json").read_bytes()
        )
        intent = saved.intent
        size = len(intent.labels)
        if (
            len(intent.metrics) != size - 1
            or len(intent.matrix) != size - 1
            or any(len(row) != size for row in intent.matrix)
        ):
            raise ValueError("Invalid intent report dimensions")
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Saved evaluation unavailable.") from exc
    rss = None
    try:
        import psutil

        try:
            rss = psutil.Process().memory_info().rss / 2**20
        except psutil.Error:
            pass
    except (ImportError, OSError):
        pass
    return Report(
        **saved.model_dump(),
        runtime=Resources(cpu_seconds=process_time(), rss_mib=rss, cuda=accelerator_memory()),
    )
