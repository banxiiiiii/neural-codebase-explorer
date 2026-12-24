import hashlib
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.ml.runtime import Runtime


@dataclass(frozen=True)
class EmbeddingConfig:
    model_id: str
    revision: str
    dimension: int
    document_prompt: str = ""
    query_prompt: str = ""
    max_tokens: int | None = None
    normalization: str = "l2-in-retrieval"
    device: str | None = None
    dtype: str | None = None
    attention: str | None = None
    pooling: str | None = None


class Embedder(Protocol):
    config: EmbeddingConfig

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class OfflineEmbedder:
    """Deterministic token overlap for development and tests."""

    config = EmbeddingConfig("offline-feature-hash", "1", 256)

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.config.dimension
        text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
        for word in re.findall(r"[^\W_]+", text.lower()):
            if len(word) < 3:
                continue
            digest = hashlib.blake2b(word.encode(), digest_size=2).digest()
            bucket = int.from_bytes(digest, byteorder="big") % self.config.dimension
            vector[bucket] += 1.0
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class JinaEmbedder:
    # Legacy CPU metadata is the canonical recipe for float32 SDPA on either device.
    # The actual execution device lives only in runtime.
    config = EmbeddingConfig(
        model_id="jinaai/jina-code-embeddings-0.5b",
        revision="4db235132dafbe56a8b9c5f59b59795ecf58a4a7",
        dimension=896,
        document_prompt="Candidate code snippet:\n",
        query_prompt="Find the most relevant code snippet given the following query:\n",
        max_tokens=2048,
        normalization="model-l2-and-l2-in-retrieval",
        device="cpu",
        dtype="float32",
        attention="sdpa",
        pooling="last-token",
    )

    def __init__(
        self,
        *,
        model_factory: Callable[..., Any] | None = None,
        cache_folder: Path | None = None,
        local_files_only: bool = False,
        batch_size: int = 4,
        device: str = "cpu",
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        self.runtime = Runtime(device)
        self._model_factory = model_factory
        self._cache_folder = str(cache_folder) if cache_folder else None
        self._local_files_only = local_files_only
        self.batch_size = batch_size
        self._model = None

    def _release(self):
        self._model = None

    def load(self):
        self.runtime.execute(self._load, self._release)

    def _load(self, device) -> None:
        """Load once; failed initialization remains retryable. No remote code is used."""
        if self._model is not None:
            return
        factory = self._model_factory
        if factory is None:
            from sentence_transformers import SentenceTransformer

            factory = SentenceTransformer
        model = factory(
            self.config.model_id,
            revision=self.config.revision,
            device=device,
            trust_remote_code=False,
            local_files_only=self._local_files_only,
            cache_folder=self._cache_folder,
            model_kwargs={
                "use_safetensors": True,
                "torch_dtype": self.config.dtype,
                "attn_implementation": self.config.attention,
            },
        )
        model.tokenizer.padding_side = "left"
        model.max_seq_length = self.config.max_tokens
        if model.get_sentence_embedding_dimension() != self.config.dimension:
            raise ValueError("Unexpected embedding dimension")
        self._model = model

    def _encode(self, texts: list[str], prompt: str) -> list[list[float]]:
        if not texts:
            return []
        return self.runtime.execute(lambda device: self._batch(texts, prompt, device), self._release)

    def _batch(self, texts, prompt, device):
        self._load(device)
        while True:
            try:
                vectors = self._model.encode(
                    texts, prompt=prompt, batch_size=self.batch_size, show_progress_bar=False
                ).tolist()
                break
            except (MemoryError, RuntimeError) as exc:
                if self.batch_size == 1 or (
                    not isinstance(exc, MemoryError) and "out of memory" not in str(exc).lower()
                ):
                    raise
                self.batch_size = max(1, self.batch_size // 2)
        if len(vectors) != len(texts) or any(
            len(row) != self.config.dimension or not all(math.isfinite(value) for value in row)
            for row in vectors
        ):
            raise ValueError("Invalid embedding output")
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts, self.config.document_prompt)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text], self.config.query_prompt)[0]


def make_embedder(backend: str, device: str = "auto") -> Embedder:
    match backend:
        case "offline":
            return OfflineEmbedder()
        case "jina":
            return JinaEmbedder(device=device, local_files_only=True)
        case _:
            raise ValueError("NCE_EMBEDDING_BACKEND must be offline or jina")
