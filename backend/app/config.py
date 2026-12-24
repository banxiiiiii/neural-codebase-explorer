import os
from dataclasses import dataclass, field
from pathlib import Path

from app.rag.provider import LLMConfig
from app.retrieval.hybrid import HybridConfig

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    workspace: Path = PROJECT_ROOT / "fixtures"
    embedding_backend: str = "offline"
    data_dir: Path = PROJECT_ROOT / ".local" / "data"
    hybrid: HybridConfig = field(default_factory=HybridConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)

    demo: bool = False
    device: str = "auto"
    reranker: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            demo=os.getenv("NCE_DEMO") == "1",
            device=os.getenv("NCE_DEVICE", "auto"),
            reranker=os.getenv("NCE_RERANKER", "disabled") == "qwen",
            workspace=Path(os.getenv("NCE_WORKSPACE", str(cls.workspace))).resolve(),
            embedding_backend=os.getenv("NCE_EMBEDDING_BACKEND", "offline"),
            data_dir=Path(os.getenv("NCE_DATA_DIR", str(PROJECT_ROOT / ".local" / "data")))
            .resolve(),
            hybrid=HybridConfig(
                dense_candidates=int(os.getenv("NCE_DENSE_CANDIDATES", "50")),
                lexical_candidates=int(os.getenv("NCE_LEXICAL_CANDIDATES", "50")),
                rrf_k=int(os.getenv("NCE_RRF_K", "60")),
            ),
            llm=LLMConfig(provider=os.getenv("NCE_LLM_PROVIDER", "disabled"),
                          model=os.getenv("NCE_LLM_MODEL", ""),
                          allow_source=os.getenv("NCE_LLM_ALLOW_SOURCE", "0") == "1",
                          timeout_seconds=int(os.getenv("NCE_LLM_TIMEOUT_SECONDS", "30"))),
        )
