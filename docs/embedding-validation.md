# Pretrained embedding validation

The default offline backend is a token-hashing demo. The optional Jina backend
performs local pretrained inference. This procedure validates model feasibility
using the original small fixture; the held-out retrieval benchmark is Phase 8.

## Installation

Use Python 3.11 or later with a compatible CPU PyTorch wheel. Phase 2 records the
actual tested platform and package versions in its JSON results. The pinned model
uses CC BY-NC 4.0; review its license before use.

From `backend/`, in an activated isolated environment:

```sh
python -m pip install 'torch==2.7.1' --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e '.[dev,model,validation]' -c constraints-model-cpu.txt
python -m pip check
```

The constraints describe the tested core CPU dependency set, not a full transitive
lock. They are optional for
other installations and do not disable host application-control policies. If a
host refuses to load a binary, use an approved compatible environment; do not
weaken system policy. No FlashAttention or GPU package is required by this setup.

## Model configuration

The model is `jinaai/jina-code-embeddings-0.5b`, pinned at
`4db235132dafbe56a8b9c5f59b59795ecf58a4a7`. Configuration includes:

- 896-dimensional vectors, last-token pooling, left padding.
- The model's natural-language-to-code query and document prefixes.
- CPU float32 inference with PyTorch SDPA attention.
- A 2,048-token input cap for this CPU configuration, including the prompt.
- The model's L2 normalization plus validation/normalization in dense retrieval.
- Batch size four, reducing toward one if inference runs out of memory.

`EmbeddingConfig` records the model/revision, prompts, dimension, token cap,
normalization, device, dtype, attention, and pooling for index versioning. Changing
these settings requires rebuilding the index. Failed inference never silently
falls back to the offline encoder.

## Download and measure

From `backend/`:

```sh
python -m app.ml.validate_embeddings --allow-download \
  --output ../.local/embedding-validation-cold.json
```

`--allow-download` explicitly permits the first model download. Weights stay in
the ignored `.local/models/` directory by default; `--cache-folder` can select
another cache. The model is approximately 1 GB on disk before runtime packages.
Only model assets are downloaded; fixture embeddings are computed locally.

Repeat from the cache without authorizing downloads:

```sh
python -m app.ml.validate_embeddings \
  --output ../.local/embedding-validation-warm.json
```

The command defaults to four CPU threads and three repetitions per query. Use
`--threads` and `--repeats` to change those settings. It reads only the project's
small owned fixture and does not invoke the production filesystem scanner or
execute fixture code. It can validate embeddings on native Windows while
production imports still require Linux/macOS or WSL.

To reuse these weights when starting the application backend from `backend/`
in a supported POSIX environment:

```sh
SENTENCE_TRANSFORMERS_HOME="$PWD/../.local/models" \
  NCE_EMBEDDING_BACKEND=jina uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The JSON report records hardware, package versions, fixture hashes, effective model
configuration, cache bytes, model load time, document encoding throughput, dense
index build time, warmed query p50/p95 latency, sampled process memory, and the
ranked results for five behavior queries. Load time includes downloads when the
cache is empty. Memory is sampled every 20 ms after importing PyTorch; it is not a
guaranteed exact peak or a universal minimum-RAM requirement. Timings over this tiny
fixture do not predict throughput over large repositories or 2,048-token inputs.

## Verify the real model

Reuse the validation cache for the opt-in smoke test (POSIX shell):

```sh
SENTENCE_TRANSFORMERS_HOME="$PWD/../.local/models" \
  NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained
```

PowerShell equivalent, from `backend/`:

```powershell
$env:SENTENCE_TRANSFORMERS_HOME = (Resolve-Path ../.local/models).Path
$env:NCE_TEST_PRETRAINED = '1'
python -m pytest -m pretrained
```

The smoke test checks real finite, normalized vectors, dimension, batch/single
consistency, runtime dtype/attention/pooling, token truncation, and fixture ranking.
Normal `pytest -m 'not pretrained'` tests inject a model factory and require no
pretrained download. They cover lazy load, prompts, bad vectors, retryable loading,
batch reduction, and inference errors; API tests check query failures preserve the
active index and return HTTP 503.

## Sources

- [Pinned Jina model card](https://huggingface.co/jinaai/jina-code-embeddings-0.5b/blob/4db235132dafbe56a8b9c5f59b59795ecf58a4a7/README.md)
- [Pinned pooling configuration](https://huggingface.co/jinaai/jina-code-embeddings-0.5b/blob/4db235132dafbe56a8b9c5f59b59795ecf58a4a7/1_Pooling/config.json)
- [Pinned prompt configuration](https://huggingface.co/jinaai/jina-code-embeddings-0.5b/blob/4db235132dafbe56a8b9c5f59b59795ecf58a4a7/config_sentence_transformers.json)
- [Sentence Transformers model API](https://www.sbert.net/docs/package_reference/sentence_transformer/SentenceTransformer.html)
