import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    workspace: Path = PROJECT_ROOT / "fixtures"
    embedding_backend: str = "offline"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            workspace=Path(os.getenv("NCE_WORKSPACE", str(cls.workspace))).resolve(),
            embedding_backend=os.getenv("NCE_EMBEDDING_BACKEND", "offline"),
        )
