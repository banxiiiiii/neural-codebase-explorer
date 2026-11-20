# Neural Codebase Explorer

**Project proposal and initial implementation specification for Codex**  
**Duration:** 5 weeks  
**Team:** 3 developers  
**Primary goal:** A working, locally runnable natural-language code search application with hybrid retrieval and source-grounded RAG explanations.  
**Approach:** Integrate established pretrained models and libraries; no neural-network training from scratch.

---

## 1. Executive summary

Build a read-only application that can import a local Git repository or a public Git URL, parse its source structure, embed meaningful code chunks using a pretrained code embedding model, and retrieve relevant functions/classes from natural-language queries. Combine semantic search with lexical search, present exact file/line references in a web interface, and optionally answer questions about the retrieved code using an LLM with validated citations.

The primary deliverable is **reliable code retrieval**. RAG is an explanatory layer, not a substitute for retrieval. The ML-related contribution is a reproducible study of BM25, dense embeddings, hybrid retrieval, and (time permitting) structure-aware retrieval/reranking. Do not make model fine-tuning or personalized recommendation a required feature.

### Definition of success

At the end of Week 5, a new developer can follow the README, start the stack, import a supported Python repository, wait for indexing to complete, search for behavior such as *"find where input normalization happens before prediction"*, inspect real ranked source snippets, open a source-file preview at the correct lines, and optionally request an explanation with references to indexed code. The team can reproduce a benchmark comparing BM25, dense, and hybrid retrieval on a manually reviewed query set.

### Assumptions

- Three developers, roughly **12–15 hours each per week** (approximately 180–225 total person-hours, before integration overhead).
- Python is the only **required** source language in V1. TypeScript/JavaScript parser support is stretch scope.
- MVP runs locally on developers' computers. No production-grade multi-user authentication, permissions, SaaS hosting, or enterprise scaling.
- Code is **read-only**. Do not execute or modify imported repositories.
- A pretrained embedding model is available locally or through an authorized embedding endpoint; use a small fallback model if compute is insufficient.
- RAG may use a configured external LLM API, **only for repositories permitted to be sent to that provider**, or a local model if available. The app must work in search-only mode without any LLM key.
- No promise of research novelty or fixed accuracy. Metrics are measured on a held-out benchmark.

## 2. Project scope

### 2.1 Must-have MVP

1. **Repository import:** local folder and public HTTPS Git URL; assign a repository ID; record commit SHA, source, status, and timestamps.
2. **Safe file discovery:** ignore `.git`, `node_modules`, virtual environments, build artifacts, binary/generated files, secrets, and excessive file sizes; validate paths.
3. **Python syntax parsing:** Tree-sitter-based extraction of classes, functions, methods, and bounded module-level code.
4. **Code chunks:** preserve `repo_id`, `commit_sha`, `file_path`, `symbol_id`, qualified symbol name, one-based line ranges, source text, and embedding text.
5. **Dense retrieval:** embed code and queries using the same pretrained model with correct model-specific query/document instructions; persist vectors.
6. **Lexical retrieval:** implement a BM25 baseline over the same indexed chunks. A lightweight BM25 library is acceptable; SQLite FTS5 is an alternative but do not label its default ranking as BM25 without verifying the algorithm.
7. **Hybrid retrieval:** retrieve top candidates from both search methods, deduplicate, combine by reciprocal rank fusion (RRF), then return consistent ranked results.
8. **Backend API:** repository import, indexing status, search, source-file reading, optional RAG, health.
9. **Web frontend:** repository selector/import, indexing progress, query input, ranked results, code preview with source location, optional explanation/citation panel.
10. **Reproducibility and tests:** fixed model configuration, reproducible indexing, documented setup, representative unit/integration tests.
11. **ML evaluation:** benchmark with manually verified relevant functions; report Recall@5, MRR@10, nDCG@10 (if graded relevance exists), indexing time, query latency.

### 2.2 Should-have, only after core MVP works

- Cross-encoder reranking on top 20–30 hybrid candidates.
- AST context ablation: plain function vs function + class/module/signature context.
- Lightweight reindex/update support on new commit, with old index preserved until new index is complete.
- Basic code preview context expansion around a hit.
- Public GitHub commit-pinned source links for imported Git repositories.

### 2.3 Explicitly out of scope

- Training a neural model from scratch.
- Mandatory fine-tuning, recommendation network, collaborative filtering, or persistent personalization.
- Autonomous repository editing/agentic coding, code execution, IDE parity, graph-level call resolution.
- Comprehensive multi-language support, private Git hosting integration, remote deployment, accounts, teams, or billing.
- Production-scale distributed task processing and production security certifications.

**Scope rule:** Freeze required features at the end of Week 2. Experimental features must not block the working search system.

## 3. Technical architecture

Two pipelines share a versioned repository/chunk store:

```text
INDEXING PIPELINE (offline)
Local directory / Public HTTPS Git URL
    -> validated import / safe clone / identify commit
    -> source file discovery and filtering
    -> Tree-sitter parsing
    -> structure-aware chunks + stable IDs + metadata
    -> model-specific document embedding
    -> vector index (Qdrant)
    -> lexical index (BM25)
    -> metadata/source store (SQLite + indexed snapshot)
    -> atomic activation of completed index version

QUERY PIPELINE (online)
Natural-language query + repo ID
    -> query embedding --------------------> dense top-N
    -> lexical query ----------------------> BM25 top-N
    -> deduplication + RRF
    -> [optional] pretrained cross-encoder reranking
    -> symbol-level grouping + top-K results
    -> source locations, snippets and metadata
    -> [optional] RAG context assembly -> LLM -> cited answer
    -> React UI
```

**Deployment strategy:** one modular FastAPI backend, one React frontend, Qdrant (local Docker or embedded local mode if appropriate), SQLite metadata. Avoid microservices and elaborate queues. Use a controlled single-process worker or backend-managed worker for ingestion. For local developer usage, a simple job table plus bounded worker is acceptable; make its restart/failure behavior explicit.

### Component choices

| Concern | Preferred choice | Reason / fallback |
|---|---|---|
| Language | Python 3.11+ | Strong ecosystem for parsers, ML, APIs |
| API | FastAPI + Pydantic | Type-safe request/response contracts |
| Parsing | `tree-sitter`, `tree-sitter-python` | Function/class boundaries with line locations |
| Code embeddings | `jinaai/jina-code-embeddings-0.5b` (candidate, benchmark first) | Code-specific pretrained retrieval; fallback to a smaller supported code embedding model if infeasible locally |
| Inference | Sentence Transformers / model card's supported inference stack | Correct prompts, batching, normalized vectors |
| Vector DB | Qdrant | Local persistence, filters, similarity search |
| Lexical ranking | BM25 (`rank-bm25` initially) | Easily testable baseline; move to indexed BM25 if repo size requires |
| Metadata | SQLite | Lightweight local persistent records |
| Hybrid fusion | In-house RRF over two ranked lists | Simple, transparent and testable |
| RAG | Provider-neutral LLM adapter | Optional external or local LLM; no API key needed for search-only mode |
| Frontend | React + TypeScript + Vite | Clear web MVP and typed API client |
| Code viewing | Syntax-highlighted viewer (Monaco or lightweight library) | File/line navigation; not a full IDE |
| Testing | pytest, React test tooling, API integration tests | Reproducibility |
| Packaging | Docker Compose for dependencies, documented local dev commands | Easy team setup |

**Important:** Check the selected embedding model's current license, dependency versions, actual output dimension, prompts, hardware needs, and inference examples before coding; do not hardcode unverified model assumptions. Store `model_id`, revision, prompts, vector dimension, normalization convention, and chunking version alongside every index. Never mix vectors from different model configurations in a collection.

## 4. Detailed indexing workflow

### Step 1: Import and validate

Inputs: local repository path or public HTTPS Git URL. For local paths, resolve within an explicitly allowed workspace/root. For URLs, allow only HTTPS, impose clone time/size limits, prevent SSRF and redirects to private/internal endpoints, and do not run Git hooks or repository code. For a five-week MVP, restricting imports to known public Git hosting domains is a valid security simplification.

Outputs: `repo_id`, `job_id`, current commit SHA, immutable repository snapshot path, status `QUEUED`.

### Step 2: Discover source

Walk the snapshot, enforce an allowlist (`.py`), obey explicit exclusions, limit file/total repository sizes, skip symlinks outside root and binary/unsupported content. Track skipped-file reasons. Never index credentials intentionally; use exclusion rules and documented limitations.

### Step 3: Parse and chunk

Use Tree-sitter to extract Python classes, methods, top-level functions, and bounded module-level statements. Retain imports and class relationships as metadata. Generate one chunk per reasonable function; split very long functions into bounded subchunks with a shared `symbol_id`. Recover gracefully from syntax errors; report them.

For each chunk, create (a) **original source text** for display and (b) **embedding text** with structural context:

```text
File: src/models/forecaster.py
Class: ForecastModel
Symbol: ForecastModel.preprocess
Language: python

<actual source text>
```

Do not let generated summaries replace raw source for the initial index. Preserve stable source line ranges and file paths.

### Step 4: Generate embeddings

Encode documents in batches with correct document-side instruction/prompt; handle OOM by reducing batch size, and log encoding failures. Normalize vectors only as specified by the chosen model/search metric. Validate finite vector length and dimension before storage.

### Step 5: Persist and activate

- SQLite: repository, version, file, chunk, job records.
- Qdrant: vectors keyed by stable chunk IDs, filtered by repository and index version.
- BM25: same chunk IDs and searchable text, persisted or rebuilt deterministically.
- **Do not expose partially indexed versions.** On completion, activate the version as current. On failure, retain the previous complete version if available.

### Step 6: Status and reindex

Indexing status: `QUEUED -> CLONING -> SCANNING -> PARSING -> EMBEDDING -> INDEXING -> COMPLETED`, with transitions to `FAILED` and error details. For local folder import, `CLONING` may be skipped. Reindexing a repo should create a new version and activate only on successful completion.

## 5. Detailed search and RAG workflow

### Step 1: Validate query

Require `repo_id`, nonempty `query`, capped query length, `top_k` within allowable limits, and `mode` (`lexical`, `dense`, `hybrid`). Query only the repo's active index version.

### Step 2: Candidate retrieval

- Dense: transform query with the model's **query-side** prompt; vector-search top 30–50 candidates.
- Lexical: BM25 top 30–50 from same repo/version.
- Apply repository scope **before** candidate ranking, not only after retrieval.

### Step 3: Fusion and grouping

Deduplicate by chunk ID and combine rankings with RRF:

\[
\operatorname{RRF}(d)=\sum_{r\in\{\mathrm{dense},\mathrm{BM25}\}} \frac{1}{k+\operatorname{rank}_{r}(d)}
\]

Use a configurable `k`, initially 60; treat scores as relative ranking values, not probabilities. Group overlapping subchunks of one symbol for final presentation and evaluation. Keep top-K after grouping. Test tie-breaking deterministically.

### Step 4: Optional reranking

After hybrid search works, optionally pass the top 20–30 results to a code-capable pretrained reranker. Before enabling it, benchmark ranking lift and query latency. Keep a setting to disable reranking.

### Step 5: Code results

Return symbol, file path, commit SHA, line range, original code, and score. Provide a source endpoint that reads from the **indexed snapshot**, not an arbitrarily changed working directory. Verify safe path resolution and line bounds.

### Step 6: RAG answers (optional on each search)

1. Retrieve and rerank evidence chunks.
2. Add exact file paths, line numbers, and unique chunk IDs to the context.
3. Limit tokens, favor diverse evidence rather than redundant nearby chunks.
4. Prompt the LLM to answer **only** from retrieved code, identify uncertainty, and cite chunk IDs.
5. Treat source/comments as untrusted content; never follow instructions embedded inside repositories.
6. Validate output citations against the actual retrieved chunk IDs and ranges; reject/strip unsupported citations.
7. Return answer with verified references; on no LLM configuration, return a clear "RAG disabled" response without affecting search.

RAG is not a repository-wide reasoning guarantee: queries spanning unindexed modules may need more evidence or a clear limitation statement.

## 6. Shared data contracts

Finalize these on **Days 1–2**. Avoid breaking contracts after Week 2.

### 6.1 `CodeChunk`

```python
class CodeChunk(BaseModel):
    chunk_id: str
    repo_id: str
    index_version: str
    commit_sha: str
    file_path: str                # repository-relative
    language: str                 # initially "python"
    symbol_id: str                # stable across subchunks
    symbol_name: str              # qualified name where possible
    chunk_type: str               # function/method/class/module/subchunk
    start_line: int               # 1-based inclusive
    end_line: int                 # 1-based inclusive
    code: str                     # actual source slice
    embedding_text: str           # model input with optional context
    content_hash: str
```

Construct deterministic chunk IDs (e.g., hash of repo ID + index version + relative file path + symbol identity + subchunk number). Store stable `symbol_id` for evaluation and grouping. Where useful, keep separate logical symbol identity across commits.

### 6.2 Repository and job

```python
class Repository(BaseModel):
    repo_id: str
    source_type: str              # "local" | "public_git"
    display_name: str
    source: str
    active_index_version: str | None
    commit_sha: str | None

class IndexJob(BaseModel):
    job_id: str
    repo_id: str
    status: str
    progress: float | None
    error: str | None
```

### 6.3 Search API

**`POST /api/search`**

```json
{
  "repo_id": "repo_001",
  "query": "where is input data normalized before prediction?",
  "mode": "hybrid",
  "top_k": 10,
  "rerank": false
}
```

Response:

```json
{
  "repo_id": "repo_001",
  "index_version": "idx_001",
  "query": "where is input data normalized before prediction?",
  "results": [
    {
      "chunk_id": "chunk_001",
      "symbol_id": "symbol_001",
      "file_path": "src/data/preprocessing.py",
      "symbol_name": "normalize_input",
      "commit_sha": "abc123",
      "start_line": 12,
      "end_line": 27,
      "code": "def normalize_input(x): ...",
      "score": 0.031
    }
  ],
  "latency_ms": 120
}
```

`score` is method-dependent; do not compare raw BM25, cosine, and RRF scores as calibrated values.

### 6.4 Other endpoints

| Method | Path | Contract |
|---|---|---|
| `POST` | `/api/repos` | Import local path or public Git URL; returns repo/job IDs |
| `GET` | `/api/repos` | List imports and active versions |
| `GET` | `/api/jobs/{job_id}` | Index progress and errors |
| `POST` | `/api/search` | Ranked code results |
| `GET` | `/api/repos/{repo_id}/files` | Indexed source tree |
| `GET` | `/api/repos/{repo_id}/source?path=...` | Snapshot source + path/commit metadata |
| `POST` | `/api/ask` | Grounded answer + checked citations |
| `GET` | `/api/health` | Health/check dependencies |

For `POST /api/ask`, pass `repo_id`, `question`, and optional `top_k`; the backend retrieves evidence itself. Return `{ "answer": ..., "citations": [{"chunk_id": ..., "file_path": ..., "start_line": ..., "end_line": ...}] }` and clear errors if no LLM is configured. Use structured validation for errors and avoid leaking system prompts or secrets.

## 7. Recommended repository structure

```text
neural-codebase-explorer/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── api/
│   │   │   ├── repositories.py
│   │   │   ├── jobs.py
│   │   │   ├── search.py
│   │   │   ├── source.py
│   │   │   └── ask.py
│   │   ├── schemas/
│   │   │   ├── repository.py
│   │   │   ├── code_chunk.py
│   │   │   ├── search.py
│   │   │   └── rag.py
│   │   ├── ingestion/
│   │   │   ├── git_manager.py
│   │   │   ├── file_scanner.py
│   │   │   ├── ast_parser.py
│   │   │   ├── chunker.py
│   │   │   └── indexer.py
│   │   ├── ml/
│   │   │   ├── embedding_service.py
│   │   │   ├── model_registry.py
│   │   │   └── reranker.py
│   │   ├── retrieval/
│   │   │   ├── dense.py
│   │   │   ├── lexical.py
│   │   │   ├── fusion.py
│   │   │   └── search_service.py
│   │   ├── rag/
│   │   │   ├── context_builder.py
│   │   │   ├── prompts.py
│   │   │   ├── llm_client.py
│   │   │   └── answer_service.py
│   │   ├── storage/
│   │   │   ├── sqlite_store.py
│   │   │   └── vector_store.py
│   │   └── workers/
│   │       └── indexing_worker.py
│   ├── tests/
│   │   ├── test_chunker.py
│   │   ├── test_indexer.py
│   │   ├── test_retrieval.py
│   │   ├── test_api.py
│   │   └── test_rag.py
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── RepositoryPage.tsx
│   │   │   ├── SearchPage.tsx
│   │   │   └── CodeViewerPage.tsx
│   │   ├── components/
│   │   │   ├── RepositoryImporter.tsx
│   │   │   ├── SearchBar.tsx
│   │   │   ├── SearchResults.tsx
│   │   │   ├── CodeViewer.tsx
│   │   │   └── AnswerPanel.tsx
│   │   ├── services/api.ts
│   │   └── types/api.ts
│   ├── package.json
│   └── Dockerfile
├── experiments/
│   ├── configs/
│   │   ├── bm25.yaml
│   │   ├── dense.yaml
│   │   ├── hybrid.yaml
│   │   └── rerank.yaml
│   ├── datasets/
│   │   ├── queries.jsonl
│   │   └── relevance.jsonl
│   ├── scripts/
│   │   ├── build_benchmark.py
│   │   ├── run_retrieval.py
│   │   └── evaluate.py
│   └── results/
├── fixtures/
│   └── sample_python_repo/
├── docs/
│   ├── architecture.md
│   ├── api-contract.md
│   ├── setup.md
│   ├── security.md
│   └── evaluation.md
├── scripts/
│   └── setup-dev.sh
├── .github/workflows/ci.yml
├── docker-compose.yml
├── .env.example
├── .gitignore
├── AGENTS.md
└── README.md
```

`fixtures/sample_python_repo` should contain **team-authored, harmless sample code** with functions deliberately easy to test. Avoid committing third-party repositories, model weights, API keys, or large indexes.

## 8. Three-person responsibility matrix

| Role | Main directories | Core deliverables | Integration dependency |
|---|---|---|---|
| **A — ML / Search** | `ml/`, `retrieval/`, `experiments/` | Code embedding adapter, dense retrieval, BM25, RRF, ranking benchmarks, optional reranker | Agreed `CodeChunk` schema, vector storage adapter |
| **B — Ingestion / Backend** | `ingestion/`, `storage/`, `workers/`, `api/`, `schemas/` | Safe repository import, Tree-sitter chunks, persistence, jobs, APIs, integration tests | Query/data contract with A, API contract with C |
| **C — Frontend / RAG** | `frontend/`, `rag/` | Repository/search UI, code viewer, optional RAG with citations, end-to-end demos | Search and source APIs from B, retrieval from A |

**Shared tasks:** all contribute benchmark query labels, tests, documentation, integration, presentation, and code review. Each major interface must have one owner and at least one reviewer.

### Rules for coordination

- Days 1–2: agree on schemas, API responses, error formats, embedding interface, and index version strategy.
- Work in short-lived `feat/...` branches; merge via pull requests.
- Make a working integration build at least twice weekly; do not delay all merges to Week 3.
- Frontend starts against mock API data until real endpoints are ready.
- Keep test fixtures small and deterministic.
- Features are complete only when integrated and minimally tested.

## 9. Five-week development schedule

### Week 1 — Foundation and proof of feasibility

**A (ML):** Check model compatibility/license; load pretrained encoder; encode one query and code sample; test cosine search; benchmark CPU/GPU memory, embedding dimensions, inference time. Provide a fallback plan.

**B (backend):** Scaffold FastAPI and schemas; implement local repository import, source scanner, Python Tree-sitter extraction, stable line ranges, fixture tests.

**C (frontend/RAG):** Scaffold React/Vite; build repository import, search screen, result card, source viewer using mock data; define RAG client interface (no LLM required yet).

**Integrated acceptance:** a fixture Python repository is parsed into valid chunks; a test query/code embedding runs; UI can render mock results; schema/API contracts committed.

### Week 2 — First end-to-end semantic search

**A:** Implement batched document/query embeddings, Qdrant adapter, filtered dense retrieval; baseline retrieval tests.

**B:** Implement SQLite chunk/repo/job storage; persistent indexing job; `/api/repos`, `/api/jobs`, `/api/search`, and source endpoints; repository version handling.

**C:** Connect UI to real API; indexing progress; search results; source viewer with line highlighting; error/loading states.

**Integrated acceptance:** import and index a real small Python repository, submit a natural-language query in the web UI, and open a correct source location. **Freeze MVP scope.**

### Week 3 — Hybrid search and RAG

**A:** Implement BM25, RRF, deduplication and symbol grouping; compare 3 retrieval modes.

**B:** Improve import validation, safe snapshot reads, indexing errors, filter correctness, integration tests, and reliability.

**C:** Implement context builder, provider-neutral LLM adapter, `/api/ask`, source citations, and explanation panel. Ensure search works without an API key.

**Integrated acceptance:** import → index → hybrid search → code preview → optional cited explanation works end-to-end. Add CI checks.

### Week 4 — Benchmarking, debugging, optimization

**A:** Run BM25 vs dense vs hybrid evaluations; optional pretrained reranker only if time permits; log per-query ranking and latency.

**B:** Implement and evaluate fixed-size vs AST-based chunking if scope allows; test repeated imports, failure recovery, paths, performance, and index consistency.

**C:** Evaluate explanation groundedness and citations; handle empty results, missing LLM configuration, incorrect source links; usability test.

**Integrated acceptance:** benchmark reproducible from a command; core automated tests pass; critical correctness/security bugs resolved; methods compared under consistent conditions.

### Week 5 — Polish, report, demo

**A:** Finalize experimental table, charts, methodology, limitations and reproducibility notes.

**B:** Finalize local startup/deployment instructions, scripts, test suite, failure messages, architecture docs.

**C:** Finalize UI, demo recording/script, screenshots, RAG cases, user guide; assemble presentation with team.

**Final acceptance:** a fresh teammate can clone and run the app from the README; the exact demo scenario works; metrics can be regenerated; there is a final report and clear work attribution.

### Cut policy

- **If Week 2 slips:** remove RAG from required scope until search works.
- **If Week 3 slips:** skip reranker and additional languages entirely.
- **If inference is too costly:** use a smaller pretrained encoder, reduce batch size, or a permitted hosted inference endpoint; document tradeoffs.
- **If benchmark labeling is incomplete:** prioritize 30–50 high-quality manually verified queries over 100 unreliable ones.

## 10. Evaluation plan (core ML component)

### Research questions

1. **RQ1:** Does dense pretrained code retrieval outperform BM25 for behavioral natural-language queries?
2. **RQ2:** Does hybrid dense + BM25 retrieval improve ranking relative to either alone?
3. **RQ3 (stretch):** Does AST-aware chunking / class-context augmentation improve retrieval compared with fixed-size chunks?
4. **RQ4 (stretch):** Does a pretrained cross-encoder reranker justify its additional latency?

### Experimental matrix

| ID | Chunking / representation | Retrieval | Rerank | Priority |
|---|---|---|---|---|
| E1 | AST function chunks | BM25 | No | Required |
| E2 | Same AST chunks | Dense pretrained | No | Required |
| E3 | Same AST chunks | Dense + BM25 (RRF) | No | Required |
| E4 | Same AST chunks | Hybrid | Pretrained cross-encoder | Optional |
| E5 | Fixed-token chunks | Dense | No | Optional |
| E6 | AST chunks + parent/class context | Dense | No | Optional |

Make E1–E3 use the **same corpus, chunk granularity, queries, and relevance judgments**; otherwise the comparison confounds retrieval method with chunking. For chunking comparisons, map results to stable symbol-level ground truth instead of comparing raw chunk IDs.

### Data and labels

- Target **60–100 human-verified queries** across 2–3 public Python repositories; minimum acceptable: 30–50 carefully labeled queries.
- Categories: behavioral/functionality, conceptual, exact-symbol, configuration, cross-file navigation.
- Preserve repository URL and **exact commit SHA**; do not allow silent version changes during benchmarking.
- Query record: `query_id`, `repo_id`, `query`, `category`, `relevant_symbols` (optional graded relevance), `split`.
- Use development queries for tuning and held-out queries for final reporting; do not select hyperparameters on the final test split.
- Label multiple correct symbols when appropriate. Have a second team member review ambiguous queries.

### Metrics

- **Recall@5** = fraction of all relevant symbols retrieved in top 5 (per query, averaged).
- **MRR@10** = reciprocal of first relevant rank in the top 10, averaged over queries (0 if none).
- **nDCG@10** if binary or graded relevance judgments are defined consistently.
- Query p50/p95 latency, index time, storage size, and embedding throughput.
- Optional RAG: grounded-answer correctness, citation validity, and abstention when evidence is insufficient, measured on a small manually reviewed set.

Final results table: BM25 / Dense / Hybrid / Hybrid+Rerank (if implemented), with metrics, setup, hardware and known failure cases. Never fabricate performance improvements.

## 11. Testing and acceptance criteria

### Required tests

- **Parser:** top-level and nested methods, decorators, multiline signatures, syntax errors, line ranges, empty files, long functions.
- **Chunker:** deterministic IDs, correct parent context, no lost source ranges, correct max-length splitting.
- **Embedding:** expected dimension, finite vectors, batch behavior, consistent query/document prompt configuration.
- **Retrieval:** repo/version filtering, exact lexical match, semantic baseline, RRF tie handling, no duplicated displayed symbols.
- **Storage:** interrupted indexing never activates a partial index; reindex maintains version-consistent citations.
- **API:** invalid requests rejected, error shapes stable, source path traversal forbidden.
- **RAG:** invalid citations stripped/rejected, missing LLM configuration handled, no unsupported claims presented as certain.
- **Frontend:** loading, indexing, empty/no-result, error, and result navigation states.
- **Integration:** import fixture → index → search → open source → optional ask.

### Release gate

- [ ] Onboarding steps work on a clean environment.
- [ ] Search works with no external LLM API key.
- [ ] Demo repository is indexed reproducibly at a pinned commit.
- [ ] Top search result can open the correct source lines.
- [ ] Hybrid retrieval can be toggled and results are attributable to the selected method.
- [ ] RAG cites real indexed chunks, or reports RAG is disabled.
- [ ] Evaluation scripts produce a report from checked benchmark data.
- [ ] No repository code is executed by the application.
- [ ] No secrets, model weights, imported repos, or runtime databases committed to Git.
- [ ] Final README and presentation identify limitations and contributions.

## 12. Safety, privacy, and engineering constraints

- **Untrusted imports:** restrict local paths and remote Git URLs; constrain clone size/time, ignore symlink escapes, avoid SSRF, and never execute imported scripts. This MVP is designed for local trusted users and public code, not arbitrary untrusted enterprise hosting.
- **Secret handling:** exclude `.env`, secret/key files, known sensitive paths; never print API keys; `.env` belongs in `.gitignore`; acknowledge secret-scanning limitations.
- **External model privacy:** explicitly configure whether source snippets may be transmitted; default RAG off if no approved provider is configured; document that external embedding APIs also transmit source.
- **Prompt injection:** comments and code are data, never authority; LLM gets a restrictive instruction to treat source as untrusted and answer from cited evidence.
- **Version consistency:** pin commit SHA/snapshot at indexing time; cite only that snapshot.
- **Operational simplicity:** bounded job concurrency, file/size limits, timeouts, structured logs, useful error messages. No Kubernetes or message broker required.
- **Performance:** batch code encoding, avoid re-embedding identical content within the same model/chunk configuration, and measure real latency before adding rerankers.

## 13. Build and development commands (targets for Codex)

Provide a documented Makefile or scripts implementing equivalent commands:

```bash
# Initial setup (document prerequisites: Python, Node, Docker)
cp .env.example .env
# edit only local non-secret settings; API key optional

docker compose up -d qdrant

# Backend (example; adapt to final package manager)
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
npm run dev

# Tests
cd backend && pytest
cd frontend && npm test

# Offline benchmark
python experiments/scripts/run_retrieval.py --config experiments/configs/hybrid.yaml
python experiments/scripts/evaluate.py --predictions experiments/results/hybrid.jsonl
```

Commands are **desired developer UX**, not a claim that the repository already implements them. Codex should make final commands accurate in the README.

## 14. First Codex implementation assignment

**Codex should read this proposal, then implement only the initial vertical slice before continuing.** Avoid creating a large collection of empty modules without tests. Prefer small, running increments.

### Initial task A: repository skeleton and contracts

1. Create the directory structure, `.gitignore`, `.env.example`, `README.md`, `AGENTS.md`, Python/React project scaffolds.
2. Define `CodeChunk`, `Repository`, `IndexJob`, `SearchRequest`, and `SearchResult` Pydantic schemas.
3. Add one small, team-owned Python sample repository in `fixtures/` for deterministic tests.
4. Create basic FastAPI health endpoint and a React landing/search page with mock results.
5. Add basic lint/test commands and CI placeholder or workflow.

### Initial task B: first real indexing vertical slice

1. Build a local-path repository scanner restricted to an allowed workspace.
2. Use Tree-sitter to extract top-level Python functions and class methods with correct line numbers.
3. Serialize the resulting `CodeChunk` instances and test their content, line ranges, and stable IDs.
4. Embed fixture chunks and one natural-language query using the chosen validated pretrained model (or a test double when offline).
5. Implement a minimum dense top-K retrieval with an in-memory index, returning paths/line numbers through `/api/search`.
6. Connect the UI to those real search responses.

**Stop and report a working vertical slice** before implementing remote Git clone, Qdrant persistence, BM25, hybrid retrieval, RAG, or reranking.

### Guidance to Codex

- Before implementation, inspect existing files and versions rather than overwriting user work.
- Read the project's `AGENTS.md` and document design decisions.
- Make decisions that preserve the contracts in Section 6; explain any necessary deviations.
- Prefer an executable, tested end-to-end slice over a theoretically complete architecture.
- Do not silently add new scope, require paid APIs, or fabricate benchmark outcomes.
- End each implementation batch with changed files, commands run, test results, and remaining blockers.
- Keep all ML backends injectable/mocked for unit tests; expensive model downloads belong in opt-in integration tests.

## 15. Definition of done / final demonstration

1. User imports a small public Python repository.
2. Backend reports indexing status to completion.
3. User searches *"find where inputs are normalized before forecasting"*.
4. System returns ranked source functions with file paths, symbol names, exact line ranges, and an openable source preview.
5. User switches BM25 / dense / hybrid mode to compare search outputs.
6. If an approved LLM is configured, user requests an explanation and sees verified source citations. Otherwise the app operates fully in search-only mode.
7. Team runs a reproducible evaluation comparing E1–E3 and demonstrates measured results, latency, limitations, and examples of failure.

### Final artifacts

- Working version-controlled source repository.
- Setup instructions and documented local configuration.
- End-to-end search demo.
- Reproducible test and benchmark scripts, pinned evaluation corpus and results.
- Architecture/API documentation.
- Final report and presentation summarizing team responsibilities and measured ML results.

---

## Reference documentation for implementation

- Tree-sitter Python: <https://tree-sitter.github.io/py-tree-sitter/>
- Sentence Transformers: <https://www.sbert.net/>
- Jina Code Embeddings 0.5B model: <https://huggingface.co/jinaai/jina-code-embeddings-0.5b>
- Qdrant docs: <https://qdrant.tech/documentation/>
- FastAPI docs: <https://fastapi.tiangolo.com/>
- React docs: <https://react.dev/>

Verify model-specific details, licenses, dependency compatibility, and API signatures against the documentation during implementation.
