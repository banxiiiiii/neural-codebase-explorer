import hashlib
import re
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class EmbeddingConfig:
    model_id: str
    revision: str
    dimension: int
    document_prompt: str = ""
    query_prompt: str = ""
    max_tokens: int | None = None
    normalization: str = "l2-in-retrieval"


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
    config = EmbeddingConfig(
        model_id="jinaai/jina-code-embeddings-0.5b",
        revision="4db235132dafbe56a8b9c5f59b59795ecf58a4a7",
        dimension=896,
        document_prompt="Candidate code snippet:\n",
        query_prompt="Find the most relevant code snippet given the following query:\n",
        max_tokens=2048,
    )

    def __init__(self) -> None:
        self._model = None

    def _encode(self, texts: list[str], prompt: str) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(
                self.config.model_id,
                revision=self.config.revision,
                device="cpu",
                trust_remote_code=False,
                model_kwargs={"use_safetensors": True},
            )
            model.tokenizer.padding_side = "left"
            model.max_seq_length = self.config.max_tokens
            if model.get_sentence_embedding_dimension() != self.config.dimension:
                raise ValueError("Unexpected embedding dimension")
            self._model = model
        return self._model.encode(texts, prompt=prompt, batch_size=4).tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts, self.config.document_prompt)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text], self.config.query_prompt)[0]


def make_embedder(backend: str) -> Embedder:
    match backend:
        case "offline":
            return OfflineEmbedder()
        case "jina":
            return JinaEmbedder()
        case _:
            raise ValueError("NCE_EMBEDDING_BACKEND must be offline or jina")
