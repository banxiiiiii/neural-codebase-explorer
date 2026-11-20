import math
import os
from pathlib import Path

import pytest

from app.ingestion.chunker import chunk_python
from app.ml.embedding_service import JinaEmbedder
from app.retrieval.dense import DenseIndex

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "sample_python_repo"


@pytest.mark.pretrained
@pytest.mark.skipif(
    os.getenv("NCE_TEST_PRETRAINED") != "1", reason="requires opt-in model download"
)
def test_jina_can_embed_fixture_and_rank_query():
    model = JinaEmbedder()
    chunks = [
        chunk
        for path in sorted(FIXTURE.glob("*.py"))
        for chunk in chunk_python(
            path.read_text(),
            file_path=path.name,
            repo_id="demo",
            index_version="test",
            commit_sha="snapshot:demo",
        )
    ]
    vectors = model.embed_documents([chunk.embedding_text for chunk in chunks])
    index = DenseIndex.build(chunks, vectors, model.config.dimension)
    vector = model.embed_query("Where do we normalize inputs before forecasting?")
    assert len(vector) == 896 and all(math.isfinite(value) for value in vector)
    assert "normalize_inputs" in {hit.symbol_name for hit in index.search(vector, 3)}
