# Neural Codebase Explorer

[中文实现详解与运行指南](docs/implementation.zh-CN.md)

Import a local Python folder or public GitHub repository, index its functions,
methods, classes, and module statements, and search for
code by describing what it does. Results show the indexed snippet and exact
source lines. The initial flow from [the proposal](neural_codebase_explorer_proposal.md#14-first-codex-implementation-assignment)
now includes durable snapshots, jobs, vector storage, BM25, and hybrid retrieval.

## Windows 11 ML demonstration

The [demo guide](docs/ml-demo.md) covers the interactive map, similar code, method comparison,
feedback, model activation and rollback. Use two PowerShell terminals from the project root.
With this machine's existing environment and Jina cache, run these commands separately.

```powershell
python dev.py --env .local/phase1-backend --demo --cached-ml backend
python dev.py --demo frontend
```

Open [the isolated demo](http://127.0.0.1:5177), choose **Index sample**, then **Search**.
Open **Models** and select **Replay simulated feedback**. Review the candidate before activating it. For a ready candidate on the simulated pairs,
use the [offline training demonstration](docs/ml-demo.md#choosing-the-training-example).
Use the setup below on a new machine. With a fresh environment, `python dev.py --demo backend`
uses the offline encoder. The [optional analytics packages](docs/ml-demo.md#setup) enable clustering.

## Run locally

Use Python 3.11 or later and Node 22.12 or later on **Windows, Linux, or macOS**.
Native Windows scanning is implemented; WSL is optional. Dependency installation
requires package-registry access. The default configuration needs no model download,
API key, database server, or Docker. Windows local-drive/NTFS capture is verified.
Final acceptance targets Windows 11. Linux and macOS remain unverified and out of scope.

From the project root, set up native dependencies once:

```sh
python dev.py setup
python dev.py doctor
```

Use `python3` on Linux/macOS or `py -3` on Windows if that is your Python command.
The helper creates an OS-specific virtual environment and installs frontend packages.
Do not copy virtual environments or `node_modules` between operating systems.

Then start two terminals from the project root:

```sh
# Terminal 1: backend with reload on Python changes
python dev.py backend
```

```sh
# Terminal 2: frontend with live updates on UI changes
python dev.py frontend
```

The same app source runs on all three platforms. See
[cross-platform development](docs/cross-platform-development.md) for native Windows
setup, existing-environment reuse, shared-source workflows, safety boundaries, and
what has actually been verified. Imported Python data still requires reindexing
after edits; app-code reload does not silently replace completed source snapshots.

Open <http://localhost:5173>. Select **Index folder** with
`sample_python_repo`, wait for the job to complete, and click **Search** with
the prefilled query. The default offline demo should rank
`normalize_inputs` in `forecast.py:1–5` first. Select **Open source** to
highlight those lines in the indexed file. Open
<http://127.0.0.1:8000/docs> to try the API directly.

Expand **Indexed source details** to see skipped-file reasons and parser omissions
for the selected completed snapshot. **Last indexing attempt** also shows available
details for failed imports. Reports retain bounded samples and full event counts;
unavailable historical reports explicitly request reindexing. Long symbols retain
all bounded fragments internally, with the best fragment per symbol shown in
search. Its source preview opens the fragment's exact inclusive lines.

To import public code, choose **Public GitHub repository** under **Import from**
and enter `https://github.com/owner/repo`. The app downloads the current
default-branch commit with bounded anonymous HTTPS requests; it runs no Git hooks
or imported code and needs no Git installation. The workspace must be writable.
Results also offer **View at commit on GitHub**. Other hosting domains, private
repositories, and custom refs are not supported yet. See
[public GitHub imports](docs/public-git-imports.md) for limits and failure behavior.

Choose **BM25 lexical** under **Search mode** to find words, identifiers, or paths
in indexed code. Try `normalize_inputs` or `forecast.py` with the sample repository.
Dense remains the default. Both modes use the same saved snippets and source
versions; switching modes clears previous results. Choose **Hybrid** to combine
dense and BM25 chunk rankings with reciprocal rank fusion. All three modes show
the selected mode and server latency; their scores are not calibrated against
each other. Lexical queries need no query
embedding and remain available when a saved index's encoder settings differ from
the server's. See [lexical search](docs/lexical-search.md) for tokenization and score
semantics, and [hybrid retrieval](docs/hybrid-search.md) for candidate limits and RRF.

Set `NCE_WORKSPACE` to an absolute directory to import your own local folders.
Its default is this checkout's `fixtures/` directory. The import field
accepts a path relative to the allowed workspace or an absolute path inside it.
To set optional configuration from a file, copy `.env.example` to `.env`
and source it before starting Uvicorn (`set -a; source .env; set +a` from the project root on
Linux/macOS, or set the corresponding PowerShell environment variables on Windows).
Start one server process. The development helper persists SQLite metadata, captured
source, and Qdrant vectors under `.local/data-windows`, `.local/data-linux`, or
`.local/data-macos`. Direct Uvicorn startup without a data override still defaults
to `.local/data/`. Restarting restores
completed indexes without reading the worktree or embedding documents again.
Interrupted jobs become failed jobs with a retry message; importing the folder
again starts a new job. Unchanged completed snapshots reuse their saved vectors.

Set `NCE_DATA_DIR` to an absolute path to select another data directory. Each data
directory belongs to one configured workspace: when changing `NCE_WORKSPACE`, use
a separate data directory. If the embedding backend/configuration changes, search
asks you to reindex for dense/hybrid search rather than mixing incompatible vectors;
lexical search continues over the saved chunks. See
[persistent storage](docs/storage.md) for recovery, retention, and backup behavior.

## Optional explanations — no API key required

Keep `NCE_LLM_PROVIDER=disabled` to use the complete search application without
an LLM. The explanation panel reports that it is disabled. Phase 9 includes the
explanation API, bounded evidence assembly, checked citations, and source navigation;
tests inject a provider rather than downloading or contacting a model.

For keyless generation later, configure an already installed local Ollama model
and explicitly permit source transmission to its loopback service. The app does
not install Ollama or download models. Live model compatibility and answer quality
remain unverified. See [explanation setup and limits](docs/explanations.md) and the
[Phase 9 report](docs/phases/phase-09-explanations.md).

## Embeddings

The manual commands below run from `backend/` with your native environment active.

The default offline encoder hashes tokens into dense vectors. Use it to
exercise the pipeline and demo the fixture query. Semantic search requires the
optional Jina encoder.

```sh
# In the activated backend environment
python -m pip install -e '.[model]'
NCE_EMBEDDING_BACKEND=jina uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The app loads Jina from cache only. Prepare its weights explicitly before indexing.
The adapter uses available CUDA hardware with CPU fallback. Set `NCE_DEVICE=cpu`
for CPU execution. The initial opt-in download is roughly 1 GB. Installation and inference need additional
disk space and RAM. Compatibility depends on the PyTorch wheels available for
your Python version and platform. Review the model's CC BY-NC 4.0 license
before use. [Jina model card](https://huggingface.co/jinaai/jina-code-embeddings-0.5b)

For the tested CPU dependency constraints, an explicit opt-in download command,
resource measurements, and cache-only validation, see
[pretrained embedding validation](docs/embedding-validation.md).

## Retrieval benchmark

The [benchmark workflow](experiments/README.md) pins three public Python repositories
and includes 60 source-linked draft queries, production-pipeline indexing, and
reproducible BM25/Jina/hybrid evaluation. The
[measured comparison](experiments/results/provisional-jina/evaluation/comparison.md)
includes Recall@5, MRR@10, nDCG@10, latency, and indexing/storage measurements.
**Results remain provisional:** human review is deferred until the system is built
and integrated, as a final acceptance task. Development continues without waiting
for review. The evaluator rejects unreviewed labels unless draft scoring is explicitly
enabled. See the [review packet](experiments/review.md) and
[Phase 8 report](docs/phases/phase-08-benchmark.md).

## Checks

With the development helper, run `python dev.py check` from the project root.
It performs the ordinary backend/frontend checks below with generation and live
model/network opt-ins disabled, including lint for the helper itself.

```sh
# From backend/ with the dev environment active
python -m pytest -m 'not pretrained'
ruff check .

# Optional, with the model dependencies installed. May download model weights.
NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained

# Optional live network smoke test; downloads a tiny public archive temporarily.
NCE_TEST_PUBLIC_GIT=1 python -m pytest -m public_git

# From frontend/
npm test
npm run build
```

See the [API contract](docs/api-contract.md) and
[architecture decisions](docs/architecture.md) for behavior, limits, and remaining work.
Track implementation progress and acceptance criteria in the [roadmap](ROADMAP.md).
See [integration and operations](docs/integration.md) for recovery controls, resource
limits, automated lifecycle coverage, and the remaining Phase 11 acceptance checks.
Phase reports in [docs/phases](docs/phases/README.md) describe each increment's
focus, implementation, module boundaries, checks, and remaining work.
