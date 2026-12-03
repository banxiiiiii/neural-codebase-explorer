from types import SimpleNamespace

import pytest

from app.ml.embedding_service import JinaEmbedder, OfflineEmbedder, make_embedder


class FakeModel:
    def __init__(self):
        self.tokenizer = SimpleNamespace(padding_side="right")
        self.calls = []
        self.dimension = 896
        self.error = None
        self.output = None

    def get_sentence_embedding_dimension(self):
        return self.dimension

    def encode(self, texts, **kwargs):
        self.calls.append((texts, kwargs))
        if self.error:
            raise self.error
        rows = self.output if self.output is not None else [[1.0] * 896 for _ in texts]
        return SimpleNamespace(tolist=lambda: rows)


def test_jina_loads_lazily_and_uses_the_same_pinned_model_for_both_sides(tmp_path):
    model = FakeModel()
    loads = []

    def factory(*args, **kwargs):
        loads.append((args, kwargs))
        return model

    embedder = JinaEmbedder(model_factory=factory, cache_folder=tmp_path, local_files_only=True)
    assert embedder.embed_documents([]) == []
    assert not loads
    embedder.embed_documents(["first", "second"])
    embedder.embed_query("question")
    assert len(loads) == 1
    args, kwargs = loads[0]
    assert args == (embedder.config.model_id,)
    assert kwargs["revision"] == embedder.config.revision
    assert kwargs["trust_remote_code"] is False
    assert kwargs["local_files_only"] is True
    assert kwargs["cache_folder"] == str(tmp_path)
    assert kwargs["device"] == "cpu"
    assert kwargs["model_kwargs"] == {
        "use_safetensors": True, "torch_dtype": "float32", "attn_implementation": "sdpa",
    }
    assert model.tokenizer.padding_side == "left"
    assert model.max_seq_length == 2048
    assert model.calls[0][1]["prompt"] == "Candidate code snippet:\n"
    assert model.calls[1][1]["prompt"] == (
        "Find the most relevant code snippet given the following query:\n"
    )
    assert model.calls[0][1]["batch_size"] == 4


@pytest.mark.parametrize("rows", [[], [[1.0]], [[float("nan")] * 896], [[float("inf")] * 896]])
def test_jina_rejects_wrong_counts_dimensions_and_nonfinite_values(rows):
    model = FakeModel()
    model.output = rows
    embedder = JinaEmbedder(model_factory=lambda *args, **kwargs: model)
    with pytest.raises(ValueError, match="Invalid embedding output"):
        embedder.embed_documents(["one document"])


def test_dimension_failure_does_not_cache_an_invalid_model():
    model = FakeModel()
    model.dimension = 10
    embedder = JinaEmbedder(model_factory=lambda *args, **kwargs: model)
    with pytest.raises(ValueError, match="Unexpected embedding dimension"):
        embedder.load()
    model.dimension = 896
    assert len(embedder.embed_query("retry")) == 896


def test_initialization_failure_can_be_retried():
    calls = []

    def factory(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("model cache unavailable")
        return FakeModel()

    embedder = JinaEmbedder(model_factory=factory)
    with pytest.raises(OSError, match="cache unavailable"):
        embedder.load()
    assert len(embedder.embed_query("retry")) == 896


def test_out_of_memory_reduces_batches_without_dropping_documents():
    model = FakeModel()
    encode = model.encode
    attempts = []

    def limited(texts, **kwargs):
        attempts.append(kwargs["batch_size"])
        if kwargs["batch_size"] > 1:
            raise RuntimeError("CPU out of memory")
        return encode(texts, **kwargs)

    model.encode = limited
    embedder = JinaEmbedder(model_factory=lambda *args, **kwargs: model)
    assert len(embedder.embed_documents(["one", "two", "three"])) == 3
    assert attempts == [4, 2, 1]
    assert embedder.batch_size == 1


@pytest.mark.parametrize("error", [RuntimeError("invalid operator"), MemoryError("no RAM")])
def test_inference_failure_is_reported_at_minimum_batch(error):
    model = FakeModel()
    model.error = error
    embedder = JinaEmbedder(model_factory=lambda *args, **kwargs: model, batch_size=1)
    with pytest.raises(type(error), match=str(error)):
        embedder.embed_query("query")
    assert len(model.calls) == 1


def test_invalid_batch_size_and_unknown_backend_are_rejected():
    with pytest.raises(ValueError, match="positive"):
        JinaEmbedder(batch_size=0)
    with pytest.raises(ValueError, match="offline or jina"):
        make_embedder("unknown")
    assert isinstance(make_embedder("offline"), OfflineEmbedder)
