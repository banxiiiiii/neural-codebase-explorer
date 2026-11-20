# Neural Codebase Explorer

Import a local Python folder, index its functions and methods, and search for
code by describing what it does. Results show the indexed snippet and exact
source lines. This is the first vertical slice from [the proposal](neural_codebase_explorer_proposal.md#14-first-codex-implementation-assignment).

## Run locally

Use Python 3.11 or later on Linux or macOS, and Node 22.12 or later. Dependency
installation requires package registry access. The default configuration
needs no model download, API key, database, or Docker.

In one terminal, from the project root:

```sh
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal, from the project root:

```sh
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. Select **Index folder** with
`sample_python_repo`, wait for the job to complete, and click **Search** with
the prefilled query. The default offline demo should rank
`normalize_inputs` in `forecast.py:1–5` first. Select **Open source** to
highlight those lines in the indexed file. Open
<http://127.0.0.1:8000/docs> to try the API directly.

Set `NCE_WORKSPACE` to an absolute directory to import your own local folders.
Its default is this checkout's `fixtures/` directory. The import field
accepts a path relative to the allowed workspace or an absolute path inside it.
To set optional configuration from a file, copy `.env.example` to `.env`
and source it before starting Uvicorn (`set -a; source ../.env; set +a` from
`backend/`). Start one server process. Restarting clears the in-memory jobs,
indexes, and captured source.

## Embeddings

The default offline encoder hashes tokens into dense vectors. Use it to
exercise the pipeline and demo the fixture query. Semantic search requires the
optional Jina encoder.

```sh
# In the activated backend environment
python -m pip install -e '.[model]'
NCE_EMBEDDING_BACKEND=jina uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The Jina adapter encodes locally on CPU. The first nonempty indexing job may
download roughly 1 GB of weights. Installation and inference need additional
disk space and RAM. Compatibility depends on the PyTorch wheels available for
your Python version and platform. Review the model's CC BY-NC 4.0 license
before use. [Jina model card](https://huggingface.co/jinaai/jina-code-embeddings-0.5b)

## Checks

```sh
# From backend/ with the dev environment active
python -m pytest -m 'not pretrained'
ruff check .

# Optional, with the model dependencies installed. May download model weights.
NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained

# From frontend/
npm test
npm run build
```

See the [API contract](docs/api-contract.md) and
[architecture decisions](docs/architecture.md) for behavior, limits, and remaining work.
