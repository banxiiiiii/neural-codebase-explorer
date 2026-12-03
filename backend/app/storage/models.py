from collections.abc import Mapping
from dataclasses import dataclass, field

from app.ml.embedding_service import EmbeddingConfig
from app.retrieval.dense import DenseIndex
from app.retrieval.lexical import BM25Index
from app.schemas.diagnostics import IndexDiagnostics


@dataclass(frozen=True)
class Snapshot:
    version: str
    commit_sha: str
    files: Mapping[str, str]
    dense: DenseIndex
    embedding: EmbeddingConfig
    chunking_version: str
    diagnostics: IndexDiagnostics | None = None
    lexical: BM25Index = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Rebuild deterministically for both newly built and restored snapshots.
        # No worktree reads, embedding calls, or additional publication boundary.
        object.__setattr__(self, "lexical", BM25Index.build(self.dense.chunks))
