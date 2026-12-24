"""Optional, cache-only integration checks on the original demo workload."""

import math
import os
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from app.config import PROJECT_ROOT, Settings
from app.main import create_app
from app.ml.embedding_service import JinaEmbedder

pytestmark = [
    pytest.mark.pretrained,
    pytest.mark.skipif(os.getenv("NCE_TEST_ML") != "1", reason="opt-in ML integration"),
]


def test_device_and_map(tmp_path: Path):
    import psutil
    import torch

    device = os.getenv("NCE_DEVICE", "cpu")
    model = JinaEmbedder(device=device, local_files_only=True)
    config = Settings(workspace=PROJECT_ROOT / "demo" / "workspace", data_dir=tmp_path)
    question = "Where do we normalize inputs before forecasting?"
    with TestClient(create_app(config, model)) as client:
        start = monotonic()
        item = client.post("/api/repos", json={"source": "sample_python_repo"}).json()
        while monotonic() - start < 180:
            job = client.get("/api/jobs/" + item["job_id"]).json()
            if job["status"] in ("COMPLETED", "FAILED"):
                break
            sleep(0.1)
        assert job["status"] == "COMPLETED", job
        assert model.runtime.device == device
        elapsed = monotonic() - start
        request = dict(repo_id=item["repo_id"], query=question, mode="hybrid", feedback=True)
        result = client.post("/api/search", json=request).json()
        scope = dict(repo_id=item["repo_id"], index_version=result["index_version"])
        hit = result["results"][0]
        assert "normalize_inputs" in {h["symbol_name"] for h in result["results"][:5]}
        url = "/api/repos/" + scope["repo_id"] + "/map"
        start = monotonic()
        while monotonic() - start < 150:
            response = client.get(url, params=dict(index_version=scope["index_version"]))
            chart = response.json()
            if chart["state"] != "pending":
                break
            sleep(0.2)
        assert chart["state"] == "ready" and chart["method"].startswith("UMAP")
        start = monotonic()
        assert client.get(url, params=dict(index_version=scope["index_version"])).json() == chart
        cached_ms = (monotonic() - start) * 1000
        related = client.post("/api/similar", json=dict(**scope, symbol_id=hit["symbol_id"])).json()
        assert related["results"] and all(
            r["symbol_id"] != hit["symbol_id"] for r in related["results"]
        )
        timings = sorted(
            client.post("/api/search", json=request).json()["latency_ms"] for _ in range(10)
        )
        vector = model.embed_query(question)
        print(
            dict(
                device=device,
                torch=torch.__version__,
                cold_index_s=elapsed,
                p50_ms=sum(timings[4:6]) / 2,
                p95_ms=timings[-1],
                rss_peak_mib=getattr(psutil.Process().memory_info(), "peak_wset", 0) / 2**20,
                gpu_peak_mib=torch.cuda.max_memory_allocated() / 2**20
                if device == "cuda"
                else None,
                map_ms=chart["build_ms"],
                cache_ms=cached_ms,
                map_bytes=len(response.content),
                symbols=len(chart["points"]),
                groups=len({p["cluster"] for p in chart["points"] if p["cluster"] >= 0}),
                first=hit["symbol_name"],
            )
        )
    model._release()
    cpu = JinaEmbedder(device="cpu", local_files_only=True)
    with TestClient(create_app(config, cpu)) as client:
        restored = client.post("/api/search", json=request).json()
        assert restored["index_version"] == scope["index_version"]
        assert restored["results"][0]["chunk_id"] == hit["chunk_id"]
        source = client.get(
            "/api/repos/" + scope["repo_id"] + "/source",
            params=dict(path=hit["file_path"], index_version=scope["index_version"]),
        ).json()
        assert hit["code"] == "\n".join(
            source["code"].split("\n")[hit["start_line"] - 1 : hit["end_line"]]
        )
        other = cpu.embed_query(question)
        assert math.fsum(a * b for a, b in zip(vector, other, strict=True)) > 0.9999


def test_local_pair_adapter_without_pretrained_weights():
    """Exercise the installed transformers API with tiny random weights. No relevance claim."""
    from tokenizers import Tokenizer
    from tokenizers.models import WordLevel
    from tokenizers.pre_tokenizers import Whitespace
    from transformers import PreTrainedTokenizerFast, Qwen3Config, Qwen3ForCausalLM

    from app.ml.reranker import QwenReranker
    from app.schemas.search import SearchResult

    tok = Tokenizer(WordLevel({"no": 0, "yes": 1, "?": 2, "[PAD]": 3, "value": 4}, unk_token="?"))
    tok.pre_tokenizer = Whitespace()
    scorer = QwenReranker("cpu")
    scorer.tokenizer = PreTrainedTokenizerFast(
        tokenizer_object=tok, pad_token="[PAD]", padding_side="left"
    )
    scorer.model = Qwen3ForCausalLM(
        Qwen3Config(
            vocab_size=5,
            hidden_size=16,
            intermediate_size=32,
            num_hidden_layers=1,
            num_attention_heads=2,
            num_key_value_heads=1,
            head_dim=8,
        )
    ).eval()
    hit = SearchResult(
        chunk_id="1",
        symbol_id="1",
        file_path="a.py",
        symbol_name="value",
        code="value",
        score=0,
        commit_sha="v",
        start_line=1,
        end_line=1,
    )
    scores = scorer.score("value", [hit, hit.model_copy(update={"code": "value " * 2000})])
    assert len(scores) == 2 and all(0 <= x <= 1 for x in scores)
