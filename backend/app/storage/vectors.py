import re
import shutil
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Protocol
from uuid import NAMESPACE_URL, uuid5

import portalocker
from qdrant_client import QdrantClient, models

from app.ingestion.chunker import stable_hash
from app.schemas.code_chunk import CodeChunk


class VectorStore(Protocol):
    def write(self, repo_id: str, version: str, chunks: tuple[CodeChunk, ...],
              vectors: list[list[float]], dimension: int) -> None: ...

    def read(self, repo_id: str, version: str, chunks: tuple[CodeChunk, ...],
             dimension: int) -> list[list[float]]: ...

    def discard(self, repo_id: str, version: str) -> None: ...

    def retain(self, versions: set[tuple[str, str]]) -> None: ...

    def close(self) -> None: ...


class QdrantVectors:
    """Isolate each immutable version's local Qdrant catalog and SQLite handles."""

    def __init__(self, path: Path) -> None:
        self._path = path.resolve()
        self._path.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._owner = (self._path / ".lock").open("a+b")
        try:
            portalocker.lock(self._owner, portalocker.LOCK_EX | portalocker.LOCK_NB)
        except portalocker.LockException as exc:
            self._owner.close()
            raise RuntimeError("Data directory is already accessed by another process") from exc

    @staticmethod
    def collection(repo_id: str, version: str) -> str:
        return "nce_" + stable_hash(repo_id, version)

    def close(self) -> None:
        with self._lock:
            if not self._owner.closed:
                portalocker.unlock(self._owner)
                self._owner.close()

    @contextmanager
    def _open(self, name: str):
        target = self._path / name
        if target.resolve() != target or target.parent != self._path:
            raise ValueError("Unsafe vector storage path")
        client = QdrantClient(
            path=str(target), force_disable_check_same_thread=True
        )
        try:
            yield client
        finally:
            client.close()

    def write(self, repo_id: str, version: str, chunks: tuple[CodeChunk, ...],
              vectors: list[list[float]], dimension: int) -> None:
        name = self.collection(repo_id, version)
        with self._lock:
            if (self._path / name).exists():
                raise FileExistsError("Candidate vector version already exists")
            # Separate catalogs prevent interrupted JSON writes from affecting an
            # active version. Close all handles before SQLite activation.
            with self._open(name) as client:
                client.create_collection("chunks", vectors_config=models.VectorParams(
                    size=dimension, distance=models.Distance.DOT,
                ))
                # DOT preserves pre-normalized float32 vectors. Ranking remains cosine.
                for offset in range(0, len(chunks), 128):
                    client.upsert("chunks", points=[
                        models.PointStruct(
                            id=str(uuid5(NAMESPACE_URL, chunk.chunk_id)), vector=vector,
                            payload={"repo_id": repo_id, "index_version": version,
                                     "chunk_id": chunk.chunk_id},
                        )
                        for chunk, vector in zip(
                            chunks[offset:offset + 128], vectors[offset:offset + 128], strict=True
                        )
                    ], wait=True)

    def read(self, repo_id: str, version: str, chunks: tuple[CodeChunk, ...],
             dimension: int) -> list[list[float]]:
        name = self.collection(repo_id, version)
        with self._lock:
            if not (self._path / name).is_dir():
                raise ValueError("Stored vector version not found")
            with self._open(name) as client:
                info = client.get_collection("chunks")
                if info.config.params.vectors.size != dimension or info.points_count != len(chunks):
                    raise ValueError("Stored vector dimension/count does not match index metadata")
                records = {}
                offset = None
                while True:
                    points, offset = client.scroll(
                        "chunks", scroll_filter=models.Filter(must=[
                            models.FieldCondition(key="repo_id",
                                                  match=models.MatchValue(value=repo_id)),
                            models.FieldCondition(key="index_version",
                                                  match=models.MatchValue(value=version)),
                        ]), limit=128, offset=offset, with_vectors=True, with_payload=True,
                    )
                    for point in points:
                        records[point.payload["chunk_id"]] = point.vector
                    if offset is None:
                        break
                if set(records) != {chunk.chunk_id for chunk in chunks}:
                    raise ValueError("Stored vectors do not match repository/version chunks")
                return [records[chunk.chunk_id] for chunk in chunks]

    def collections(self) -> set[str]:
        with self._lock:
            return {path.name for path in self._path.iterdir()
                    if re.fullmatch(r"nce_[0-9a-f]{64}", path.name) and path.is_dir()}

    def _remove(self, name: str) -> None:
        target = self._path / name
        # Verify the resolved absolute target before recursive deletion. Never
        # traverse an alias or delete outside this adapter's named storage root.
        if target.resolve() != target or target.resolve().parent != self._path:
            raise ValueError("Unsafe vector cleanup path")
        if target.exists():
            shutil.rmtree(target)

    def discard(self, repo_id: str, version: str) -> None:
        with self._lock:
            self._remove(self.collection(repo_id, version))

    def retain(self, versions: set[tuple[str, str]]) -> None:
        names = {self.collection(*key) for key in versions}
        with self._lock:
            for name in self.collections() - names:
                self._remove(name)
