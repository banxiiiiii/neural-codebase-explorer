# Section 14 architecture

```mermaid
flowchart LR
    UI[React UI] --> API[FastAPI]
    API --> Job[Single indexing worker]
    Job --> Scan[Read allowed Python files]
    Scan --> Parse[Tree-sitter definitions]
    Parse --> Encode[Embed documents]
    Encode --> Store[Activate snapshot in memory]
    API --> Query[Embed query]
    Query --> Store
    Store --> Results[Rank snippets and serve captured source]
```

A local import reads Python files into memory and derives a source revision
from that captured manifest. Tree-sitter extracts top-level functions and
methods, including decorated and async definitions and methods in nested
classes. It skips invalid definitions while retaining valid definitions it can
recover. Each chunk keeps its original source lines, content hash, and
separate embedding text. Symbol IDs use the repository, relative path,
qualified name, and duplicate ordinal. Chunk IDs add the index version. The
version also includes the chunking rules and embedding configuration.

The worker uses one indexing thread and publishes a complete snapshot in a
single locked update. Failure leaves the previously published snapshot
searchable. One encoder instance handles document and query batches. The
snapshot records model ID, pinned revision, query and document prompts,
vector dimension, normalization, and chunking version. Retrieval validates
dimensions and finite values, L2-normalizes vectors, and ranks by cosine with
deterministic ties. The Jina adapter is pinned to the documented model
revision, loads safetensors without remote code, and limits inputs to 2,048
tokens for this first CPU configuration. [Pinned model revision](https://huggingface.co/jinaai/jina-code-embeddings-0.5b/commit/4db235132dafbe56a8b9c5f59b59795ecf58a4a7)

The scanner anchors file reads to the configured root using POSIX directory
descriptors and skips symlinks, hidden entries, common build and dependency
folders, known sensitive names, non-UTF-8 files, and likely binary content.
The first slice caps each file at 128 KiB and each repository at 500 files,
4 MiB of accepted source, and 2,000 chunks. The worker retains eight
repositories and 32 job records per process. Exclusions are name-based and
cannot detect secrets embedded in otherwise allowed source. Keep the server
on loopback and point it at folders you intend to index.

Next increments cover commit-pinned Git imports, storage in SQLite and Qdrant,
persistent jobs, more complete Python chunking and scan diagnostics, BM25/RRF,
optional RAG, and the labeled retrieval benchmark. Verify pretrained inference
and measure CPU memory, indexing time, and latency before selecting the default
semantic encoder.
