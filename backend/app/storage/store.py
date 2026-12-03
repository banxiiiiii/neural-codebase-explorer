import json
import logging
from pathlib import Path
from types import MappingProxyType

from app.ml.embedding_service import EmbeddingConfig
from app.retrieval.dense import DenseIndex
from app.schemas.code_chunk import CodeChunk
from app.storage.models import Snapshot
from app.storage.sqlite import SqliteMetadata
from app.storage.validation import validate_source_chunks
from app.storage.vectors import QdrantVectors, VectorStore

LOGGER = logging.getLogger(__name__)


class SnapshotStore:
    """Stage vectors before SQLite publication; collect unreferenced versions later."""

    def __init__(self, directory: Path, workspace: Path, *, vectors: VectorStore | None = None):
        directory.mkdir(parents=True, exist_ok=True)
        self.vectors = vectors or QdrantVectors(directory / "vectors")
        try:
            self.metadata = SqliteMetadata(directory / "metadata.sqlite3", workspace)
        except BaseException:
            self.vectors.close()
            raise

    def close(self) -> None:
        try:
            self.metadata.close()
        finally:
            self.vectors.close()

    def recover(self) -> None:
        self.metadata.recover_jobs()
        try:
            self.cleanup()
        except Exception:
            LOGGER.warning("Orphan cleanup deferred; active versions will still be validated")

    def cleanup(self) -> None:
        self.metadata.prune_inactive()
        self.vectors.retain(self.metadata.references())

    def stage(self, repo_id: str, snapshot: Snapshot) -> None:
        validate_source_chunks(repo_id, snapshot.version, snapshot.commit_sha,
                               snapshot.files, snapshot.dense.chunks)
        if not self.metadata.has_version(repo_id, snapshot.version):
            self.vectors.discard(repo_id, snapshot.version)
            self.vectors.write(
                repo_id, snapshot.version, snapshot.dense.chunks,
                [list(row) for row in snapshot.dense.vectors], snapshot.embedding.dimension,
            )

    def discard(self, repo_id: str, version: str) -> None:
        if (repo_id, version) not in self.metadata.references():
            self.vectors.discard(repo_id, version)

    def load(self, repo_id: str, version: str) -> Snapshot:
        header, files, encoded = self.metadata.version(repo_id, version)
        embedding = EmbeddingConfig(**json.loads(header["embedding"]))
        chunks = tuple(CodeChunk.model_validate_json(item) for item in encoded)
        validate_source_chunks(repo_id, version, header["commit_sha"], files, chunks)
        vectors = self.vectors.read(repo_id, version, chunks, embedding.dimension)
        return Snapshot(
            version, header["commit_sha"], MappingProxyType(files),
            DenseIndex.restore(chunks, vectors, embedding.dimension), embedding,
            header["chunking_version"],
            self.metadata.version_diagnostics(repo_id, version),
        )
